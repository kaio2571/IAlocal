# Auditoria comparativa do backend de downloads e gerenciamento de modelos

**Data:** 2026-12-12  
**Base auditada:** `main` do IAlocal  
**Escopo:** Ollama pulls, downloads Hugging Face de modelos especializados (TTS/imagem), catálogo universal, preparação/ativação e armazenamento de artefatos.  
**Classificação:** auditoria documental do código versionado. Não representa homologação física do Zyphon.

## 1. Resumo executivo

O IAlocal já ultrapassou o padrão de um downloader simples. A implementação tem ledger persistente, locks entre processos, cancelamento supervisionado, reconciliação com o inventário real do Ollama, revisão remota fixada no Hugging Face, limites de concorrência, reserva de espaço, isolamento de worker, recibos e separação entre download e preparação.

A auditoria identificou, no entanto, uma lacuna importante entre os fluxos e o rigor de alguns gerenciadores consolidados: **a verificação criptográfica local e o ciclo transacional de publicação não são uniformes entre categorias de modelos**.

Não se recomenda reimplementar mecanismos que já pertencem aos runtimes upstream. O Ollama já gerencia blobs e verifica SHA-256 durante o pull. O Hugging Face Hub já possui cache por conteúdo, snapshots imutáveis por revisão, reutilização de blobs/chunks e ferramentas de verificação do cache. O IAlocal deve integrar essas garantias e registrar evidências próprias onde o fluxo especializado publica artefatos diretamente no workspace.

## 2. Componentes examinados na main

| Componente | Responsabilidade observada |
|---|---|
| `agent/ollama_download_manager.py` | Ledger persistente de pulls, estado por job, cancelamento, recuperação e reconciliação |
| `agent/media_model_manager.py` | Catálogo allowlisted, preflight, plano multi-repositório, worker Hugging Face, progress, staging e recibos |
| `agent/universal_model_catalog.py` | Catálogo SQLite, sincronização de fontes e metadados |
| `agent/voice_install_manager.py` | Preparação, benchmark, ativação e integridade de modelos de voz |
| `agent/gguf_integrity.py` | SHA-256 por arquivo e manifesto agregado para integridade de GGUF |
| `agent/install_release.py` | Ativação atômica de releases do Agent com troca de diretórios e preservação de rollback |
| `docs/roadmap/download-lifecycle-audit.md` | Contratos, riscos residuais e evidências de homologação dos downloads |

## 3. Comparação com padrões consolidados

A comparação abaixo usa capacidades documentadas de Hugging Face Hub, Ollama, Docker e Nix. Não afirma que esses produtos possuam exatamente a mesma arquitetura ou escopo do IAlocal.

| Capacidade | IAlocal na main | Referência consolidada | Avaliação |
|---|---|---|---|
| Download retomável | Ollama delega retomada ao runtime; Hugging Face usa cache/snapshot do Hub | Ollama pull retomável; HF Hub cache/chunk reutilizável | Boa integração, mas retomada pós-reinício do servidor Ollama depende do runtime |
| Identidade imutável | Revisão HF é resolvida e persistida; Ollama usa digest por blob | HF commit revision; Docker digest | Boa |
| Cache por conteúdo | HF cache configurado em diretório próprio; não há deduplicação transversal garantida pelo registry do IAlocal | HF blobs/chunks; Docker content-addressable store | Evoluir integração e governança do cache, não duplicar cache HF sem motivo |
| Integridade após transferência | Hugging Face: validação de lista/caminhos/tamanhos; GGUF: ferramenta SHA-256 própria; Ollama: digest upstream | HF cache verify; Docker digests; Nix store verify | **Lacuna principal:** SHA-256 próprio por artefato no receipt HF especializado |
| Concorrência e admissão | Lock de thread + flock no host; teto de dois downloads especializados; reserva agregada de disco | Package managers/registries controlam concorrência e reutilização | Boa base; política deve ser adaptativa e configurável |
| Recuperação após reinício | Ledger e reconciliação de processos/status | Durable job/state + cache do executor | Boa, com limites do upstream explicitados |
| Segurança de filesystem | Validação de caminhos, symlink checks, permissões restritas e process groups | Sandboxing e store imutável são comuns em gerenciadores robustos | Há limite documentado de TOCTOU: não equivale a operações openat/O_NOFOLLOW transacionais em cada criação |
| Preparação separada de download | TTS: download, prepare, benchmark, ready/activate | Separação de aquisição e instalação é padrão | Boa |
| Commit/publicação atômica | Agent possui troca atômica em install_release; fluxo HF publica arquivos no destino gerenciado e só então escreve receipt | Nix mantém artefatos imutáveis e troca referências/profiles atomicamente | **Lacuna arquitetural:** falta contrato genérico de publicação transacional para modelos HF |
| Rollback de modelos | Não uniforme; TTS suporta ativação/seleção, mas rollback não é contrato comum de todas as categorias | Nix preserva versões e permite rollback; Docker referencia por digest | Evoluir por modelo/revisão sem copiar cegamente a arquitetura de package manager |
| Desinstalação/cache GC | Existem rotas e limpeza segura de histórico; limpeza do histórico não remove dados | HF cache prune; Docker prune; Nix GC | Falta política única de referências/leases e garbage collection seguro entre catálogo, modelos e caches |
| Proveniência | Receipts com origem/revisão/licença/plano | Lockfiles/manifests de artefatos | Fortalecer com checksums, política de assinatura/confiança e schema versionado |

## 4. Achados concretos no código

### 4.1 Já implementado

**Ollama**
- Ledger em `Catalog/ollama-downloads`, com arquivo por job.
- Gravação atômica do JSON, `fsync`, permissões restritas e `flock`.
- Estados distintos: running, cancelling, completed, failed, cancelled, interrupted e uninstalled.
- Cancelamento por job id; desconexão do navegador não encerra o worker.
- Deduplicação de tentativas simultâneas por modelo.
- Inventário online `/api/tags` como fonte de verdade; manifests locais são fallback somente offline.
- Reconciliação do histórico com presença/ausência do modelo.
- Progresso por digest, sem fingir que é percentual global do modelo.

**Hugging Face / TTS / imagem**
- Catálogo allowlisted: o cliente não escolhe URL arbitrária.
- Inspeção de metadados antes de iniciar; revisão remota fixada por repositório.
- Allow-patterns e validação de caminhos relativos.
- Token validado, enviado apenas pelo ambiente do worker e não persistido no state JSON nem na linha de comando.
- Ambiente Python isolado para downloads, workers limitados e teto de duas tarefas concorrentes.
- Locks intra e interprocessos, supervisão de grupo de processos, estado durável e polling após reload.
- Reserva de espaço soma o restante de tarefas ativas e reserva operacional.
- Fluxo de voz separa download, preparação, benchmark, ativação e estado ready.
- Recibos deixam de ser prova isolada de instalação: presença/completude e tamanho dos artefatos são reconciliados com o disco.

**Integridade reutilizável**
- `agent/gguf_integrity.py` calcula SHA-256 por arquivo e hash agregado.
- `agent/install_release.py` usa troca atômica de diretórios no Linux e preserva cópia anterior para rollback.

### 4.2 Lacunas e riscos residuais

1. **Receipt HF sem SHA-256 próprio por arquivo:** o plano persiste caminho e tamanho, mas `_download_plan_complete` verifica presença, tipo regular, caminho e tamanho. O receipt declara `verified_by: huggingface_hub.snapshot_download`, mas não registra hash local de cada arquivo. O Hub tem mecanismos próprios de cache/consistência; isso não equivale a um manifesto de verificação independente mantido pelo IAlocal para os arquivos publicados em `Models/Downloads`.

2. **Publicação não transacional uniforme:** os arquivos são baixados no destino final administrado. O estado/receipt só é concluído após validar o plano, mas não há um mecanismo genérico de geração imutável em staging, validação completa e troca atômica para tornar o novo modelo visível. Uma queda pode deixar arquivos parciais no destino, ainda que a reconciliação não deva tratá-los como prontos.

3. **TOCTOU no filesystem:** os testes de confinamento detectam symlinks preexistentes e revalidam caminhos no worker. A auditoria anterior já reconhece que isso não equivale a operações de criação/abertura com dirfd + `openat/O_NOFOLLOW` em cada componente; outro processo sob a mesma conta poderia competir entre a checagem e a escrita.

4. **Retry/backoff ainda não é uma política comum de jobs:** o catálogo universal usa retry/backoff para sincronização de metadados; os workers de download não mostram uma política uniforme de tentativas com classificação transitória/permanente, jitter, Retry-After e deadline total. O retry precisa respeitar a semântica de retomada do executor e nunca repetir indefinidamente erro de autenticação, licença, tamanho ou integridade.

5. **Concorrência estática:** `MAX_CONCURRENT_DOWNLOADS=2` e `HF_DOWNLOAD_WORKERS=4` são limites explícitos. São seguros como baseline, mas ainda não são adaptados a I/O pressure, espaço livre, rede ou carga local. Qualquer adaptação deve ser conservadora e nunca ultrapassar limites de memória/disco.

6. **Cache e garbage collection sem um plano unificado de referências:** o cache HF é compartilhado no workspace, mas o ciclo de retenção precisa compreender receipts, modelos ativos, versões anteriores, jobs e snapshots. Limpeza de histórico é corretamente separada de remoção de pesos; ainda falta política de GC baseada em referências/leases, dry-run, retenção e exclusão segura.

7. **Rollback heterogêneo:** o Agent tem um padrão de release atômico; o fluxo TTS dispõe de preparação/ativação; modelos de imagem e outros pesos especializados não possuem o mesmo contrato de versões imutáveis, promoção e rollback comprovado.

8. **Homologação física pendente:** o relatório existente marca como NOT_RUN downloads reais representativos Hugging Face, pull/cancelamento/retomada Ollama, navegação/cancelamento real, integridade pós-download, medição de espaço/I/O e recuperação no Zyphon. CI não prova esses comportamentos.

## 5. Arquitetura-alvo recomendada

Evoluir para um **Model Artifact Lifecycle Manager** como camada de coordenação, preservando os executores especializados:

- Ollama continua responsável por pulls e blobs próprios.
- Hugging Face Hub continua responsável por transferência, retomada e cache do Hub.
- llama.cpp/ComfyUI/TTS continuam responsáveis por preparação e execução específicas.
- O novo coordenador cuida de identidade, manifesto, integridade, dependências, staging, promoção, recibos, rollback, referências e GC.

### Ciclo de vida canônico

```text
DISCOVER
  -> RESOLVE_REVISION
  -> PLAN_DEPENDENCIES
  -> ADMISSION (disk / concurrency / resource budget)
  -> DOWNLOAD (provider-native resumable workers)
  -> VERIFY (provider digest + local manifest where applicable)
  -> PREPARE (runtime-specific; isolated)
  -> SMOKE_TEST / BENCHMARK
  -> COMMIT (atomic publication / immutable version)
  -> READY
```

Qualquer falha antes de COMMIT deve deixar a versão atual ativa e manter a tentativa como recuperável ou falha diagnosticável. O commit só pode ocorrer depois da verificação e da preparação exigida para aquela classe de modelo.

### Manifesto de artefatos

Cada artefato especializado deve ter um manifesto versionado, com:
- `schema_version`, `model_id`, `provider`, `repo_id`, `revision` imutável;
- dependências e papéis (weights, tokenizer, VAE, text encoder, configs, adapters);
- caminho relativo, tamanho esperado e observado;
- SHA-256 calculado localmente quando a origem não fornecer uma verificação local verificável/reutilizável;
- digest upstream e tipo de digest quando disponível;
- licença e origem;
- versão do downloader, runtime e preparação;
- estado de verificação, preparação, ativação e última validação.

Não recalcular gigabytes em cada polling. Hash é calculado uma vez no worker ao fim do download, persistido no manifesto e revalidado sob demanda, ao importar, antes de ativar quando a política exigir, e durante uma auditoria explícita de integridade. Para Ollama, registrar os digests fornecidos pelo runtime, sem duplicar o armazenamento de blobs.

### Publicação e rollback

- Baixar/preparar numa geração/version directory imutável dentro do mesmo filesystem do destino.
- Verificar manifesto e testar runtime antes da promoção.
- Promover alterando atomicamente um ponteiro/registro ativo ou com troca atômica de diretório suportada pelo filesystem.
- Preservar pelo menos a última versão funcional, conforme política de espaço.
- Rollback deve alterar somente a referência ativa; não apagar pesos antigos durante a transação.
- Só GC pode apagar gerações sem referências e sem leases ativos.

### Retry e orçamento adaptativo

- Erros transitórios de rede/servidor: backoff exponencial limitado, jitter e respeito a `Retry-After`.
- Erros permanentes (auth, licença, repositório, manifesto inválido, checksum divergente): interromper e explicar ação necessária.
- Repetição sempre no mesmo revision/digest planejado; nunca resolver silenciosamente branch móvel durante retry.
- Orçamento global deve somar bytes restantes já reservados, reserva operacional e estimativa da próxima transferência.
- Concorrência adaptativa deve observar disco livre, I/O PSI, CPU, memória, rede e prioridades de jobs; limites hard-coded permanecem como teto de segurança.
- Expor limites ao usuário como política simples (econômica/equilibrada/rápida), mantendo decisões automáticas dentro dos tetos seguros.

## 6. Plano de implementação por gates

### Fase A — Integridade verificável dos downloads HF
- Estender manifesto por arquivo com SHA-256 local e metadados de origem.
- Calcular hash em streaming/worker depois da transferência; não no polling.
- Verificar tamanho + hash antes de emitir receipt como verified.
- Fazer reconciliação com hash em auditoria sob demanda, e detectar corrupção/alteração após instalação.
- Compatibilidade explícita para receipts legados, sem afirmar retrospectivamente que foram verificados.

**Gate:** teste de arquivo alterado, truncado, substituído, symlink, reordenação de plano, repetição idempotente e arquivo de múltiplos gigabytes com memória limitada.

### Fase B — Staging e commit atômico de modelos
- Versões imutáveis por modelo/revision/manifest hash.
- Baixar no staging, não sobre a versão ativa.
- Validar dependências e smoke test apropriado ao runtime.
- Promover atomicamente no mesmo filesystem.
- Preservar versão anterior para rollback.

**Gate:** interrupção injetada em cada etapa não deixa o modelo parcialmente ativo; rollback recupera última versão pronta.

### Fase C — Retry, recuperação e supervisão unificados
- Classificador de erros por provider.
- Backoff/jitter/Retry-After e timeout/deadline.
- Recuperação de jobs e reservas órfãs.
- Idempotência entre múltiplas instâncias do Agent.
- Estado terminal escrito por um único dono do job.

**Gate:** falhas simuladas de rede, timeout, restart do Agent, restart do provider, cancelamento concorrente e tentativas duplicadas.

### Fase D — Cache e GC referencial
- Banco/índice de blobs e snapshots com referências de receipts, jobs, modelos ativos e versões rollbackáveis.
- Deduplicação somente quando identidade criptográfica comprovar igualdade.
- GC dry-run, relatório de espaço recuperável, retenção e leases.
- Nunca apagar arquivos pertencentes ao Ollama ou cache HF fora das APIs/regras do respectivo provider.

**Gate:** fixtures com arquivos compartilhados por versões, jobs ativos, rollback e caches órfãos; nenhum arquivo alcançável pode ser removido.

### Fase E — Orquestração adaptativa e telemetria
- Orçamento global de CPU/RAM/disco/I/O/rede.
- Scheduler com prioridade e fairness.
- Limites conservadores e explicação legível ao usuário.
- Métricas de throughput, tempo estimado, bytes verificados e motivo de pausa.

**Gate:** benchmarks repetíveis e validação em Zyphon sem pressão de memória/OOM ou saturação indevida de I/O.

## 7. Matriz obrigatória de homologação Zyphon

Executar e registrar separadamente:
1. Download real de modelo HF pequeno e representativo, incluindo interrupção/retomada.
2. Download multi-source (ex.: modelo de imagem com VAE/text encoder) e verificação de todas as dependências.
3. Pull Ollama com múltiplos digests, cancelamento e retomada; testar separadamente reinício do Agent e reinício do servidor Ollama.
4. Alterar/truncar um arquivo depois do download e comprovar detecção por auditoria de integridade.
5. Interromper o processo durante staging, verificação, preparação e commit; confirmar que versão ativa permanece válida.
6. Testar rollback e GC com versões compartilhando artefatos.
7. Medir throughput, CPU, memória, disco livre, I/O PSI e page faults; validar operação simultânea.
8. Confirmar que o status READY corresponde a pesos íntegros, dependências completas e smoke test aprovado.

Cada resultado deve registrar commit, modelo/revisão/digests, host, filesystem, versões do Agent/provider, logs e métricas. Não substituir NOT_RUN por PASS sem evidência real.

## 8. Decisão técnica

**Estado atual:** arquitetura funcional e bem endurecida em vários aspectos, porém não equivalente ao nível de garantias de um store imutável e transacional como Nix em todos os fluxos de modelos.

**Maior ganho imediato:** manifesto SHA-256 para artefatos HF especializados e publicação por staging/commit atômico. Esses dois mecanismos reduzem risco de recibos que não provam conteúdo íntegro e de instalações parcialmente visíveis.

**Não fazer:** criar outro downloader de baixo nível para substituir Ollama/Hugging Face, duplicar o cache do provider sem demonstrar ganho, calcular hashes completos em cada polling, ou apagar caches/blobs por heurística de espaço.

**Licença:** documentação e novos artefatos deste trabalho no repositório seguem GPL-3.0-only, em conformidade com a política do projeto. A licença de pesos baixados continua sendo a licença declarada pelo respectivo repositório/modelo.

## 9. Referências técnicas

- Ollama API — Pull a Model: https://github.com/ollama/ollama/blob/main/docs/api.md#pull-a-model
- Hugging Face Hub — Download files: https://huggingface.co/docs/huggingface_hub/en/guides/download
- Hugging Face Hub — Cache and integrity verification: https://huggingface.co/docs/huggingface_hub/guides/manage-cache
- Docker — Image pull, content-addressable store and digests: https://docs.docker.com/reference/cli/docker/image/pull/
- Nix — Atomic upgrades and rollbacks: https://nix.dev/manual/nix/2.36/
- Nix — Store integrity verification: https://nix.dev/manual/nix/2.36/command-ref/new-cli/nix3-store-verify
