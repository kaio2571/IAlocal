# IAlocal Agent (Linux preview)

Agente local do IAlocal, com inventário de leitura e execução de conversas compartilhadas entre agentes especializados. A versão 0.31.81 adiciona memória persistente por conversa: transcrições SQLite, índice lexical FTS5 e recuperação híbrida seletiva com embeddings locais calibrados, com janela recente de até 2.048 tokens no Chat normal. A versão 0.31.69 aplica política GPU-first aos cinco especialistas, solicita o máximo de camadas que o Ollama consegue acomodar na GPU, mede o offload real por `size_vram` e a atividade/ocupação de VRAM pela AMDGPU, e descarrega o modelo antes da próxima etapa. A versão 0.31.68 dimensiona o contexto dos cinco especialistas pelo AMCS por modelo, compacta histórico e handoffs sem cortar o pedido atual e respeita o orçamento de saída do Think. A versão 0.31.67 corrige a negociação do Think por modelo via metadados locais do Ollama e preserva o diagnóstico da etapa/especialista que falha no pacote cooperativo de cinco modelos. A versão 0.31.66 adiciona o pacote cooperativo de cinco especialistas selecionável pelo Chat, com execução sequencial, handoff controlado de contexto e descarga dos modelos após cada etapa. A versão 0.31.65 corrige o upload binário de anexos e conecta a inspeção read-only do CodeHub ao mesmo turno do Chat. A versão 0.31.48 adiciona a fundação Codehub para registro de repositórios Git, branches/worktrees isoladas, histórico, commits de arquivos staged e checkpoints recuperáveis. A versão 0.31.46 adiciona telemetria nativa de recursos para o monitor flutuante compartilhado; a versão 0.31.45 corrige o despacho HTTP DELETE do histórico de conversas: o handler dedicado não pode ser sobrescrito pelo alias de POST. A versão 0.31.45 adiciona geração progressiva de artefatos HTML com checkpoints duráveis no Artifact Workspace, revisão/hash por snapshot e prévia estática isolada. Mantém suporte a Linux com systemd e Python 3.10+, manifesto de ambiente versionado e diagnóstico local de toolchains. Inclui histórico pesquisável no padrão do Chat, exclusão individual de conversas não ativas, limpeza dos workspaces de artefatos pertencentes ao histórico, recuperação de sessões órfãs após reinício e cancelamento cooperativo das equipes.


### IA Engine Core — contratos e arquitetura (revisão 1.2; API v1 aditiva)

O núcleo mantém os contratos v1 para assets imutáveis, canonical samples, proveniência, datasets, experimentos, recipes, adapters, providers, compatibilidade, jobs e avaliação. A revisão arquitetural 1.1 adiciona contratos tipados para categorias de objetos, ciclos de vida ortogonais, capabilities, manifests de componentes, políticas de segurança, workers, perfis e leases de recursos, pedidos de execução, planos de treinamento, checkpoints retomáveis, snapshots de ambiente, arquiteturas, modelos, workflows, ferramentas e telemetria.

A especificação está em `docs/architecture/ia-engine-core-v1.md`; os contratos de runtime estão em `engine_contracts.py` e `engine-contracts-v1.schema.json`. A revisão é aditiva e mantém `ENGINE_CONTRACT_API = "1"`. Contratos e schemas não significam que os serviços estejam operacionais: Asset Registry/Object Store, Worker Runtime, scheduler, ResourceCoordinator/scheduler e integração do ledger com consumidores físicos, Training Engine, Composition Runtime e Evaluation workers continuam etapas de implementação separadas.

### IA Engine — Model Studio e preparação de datasets (0.31.96)

O Model Studio adiciona uma etapa local e auditável de preparação de datasets: importa JSONL nos formatos ChatML, Alpaca e ShareGPT, normaliza para mensagens ChatML, remove duplicatas exatas, calcula SHA-256 e registra o conjunto em SQLite privado sob o estado do Agent. O importador aplica limites de bytes, linhas, exemplos, mensagens e quota total; rejeita papéis desconhecidos, conteúdo multimodal e JSON inválido. A listagem expõe somente metadados, nunca o conteúdo do dataset ou caminhos locais.

O diagnóstico lê o inventário físico e a telemetria já existentes, detecta alvos ROCm quando possível e reporta presença de bibliotecas sem importá-las. Presença de PyTorch/PEFT/TRL não é interpretada como compatibilidade de kernel. Para Linux + gfx1010, QLoRA/bitsandbytes é um caminho candidato porque as wheels Linux ROCm 7.14.0/10.0.0 e a matriz TheRock mais recente listam esse alvo; a pilha local ainda não foi homologada quanto a operações NF4, backward, optimizer e resultados numéricos. O Unsloth possui evidência específica da RX 5700 XT no Windows, mas seu rastreador não valida Linux bare-metal. Treinamento continua desativado.

Rotas: `GET /v1/engine/model-studio/status`, `GET /v1/engine/model-studio/datasets`, `POST /v1/engine/model-studio/datasets` e `POST /v1/engine/model-studio/datasets/delete`. A API usa o roteador de compatibilidade existente e a mesma autorização loopback/origem. O plano técnico, a matriz de compatibilidade, os riscos de kernels gfx1010 e os gates de homologação estão documentados em `docs/research/model-studio-training-readiness-2026-12-27.md`. O primeiro corte expõe remoção explícita do registro local, mas não exportação, treinamento ou comandos de shell. A remoção é lógica no SQLite e não promete apagamento forense dos blocos de armazenamento. O pipeline de dados não verifica a titularidade/licença declarada pelo usuário; origem e licença são metadados informativos e exigem validação independente.

### Think, anexos, telemetria e orquestração híbrida por DAG (0.31.92)

A versão 0.31.92 agenda tarefas independentes em ondas concorrentes somente quando `OLLAMA_NUM_PARALLEL` está explicitamente legível e a admissão conservadora de KV/RAM/VRAM permite os slots. Dependências permanecem barreiras obrigatórias; offload parcial em GPU ou capacidade desconhecida mantém inferência serial. O runtime limita chamadas concorrentes, bloqueia novas admissões durante o encerramento, aguarda todas as inferências ativas e descarrega uma única vez. Falhas transitórias de especialistas, Auditor e síntese recebem no máximo uma recuperação adicional; resultados parciais e validações permanecem explícitos.

A aba Agentes compartilha o perfil Think persistido com o Chat e encaminha a seleção para cada inferência sequencial: planejamento, especialistas, auditoria e síntese. O resultado real depende dos recursos de raciocínio anunciados pelo modelo e de seu template Ollama.

O composer aceita até 10 anexos por conversa, com 100 MiB por arquivo e 250 MiB de reserva por conversa. O navegador envia fragmentos binários de 4 MiB com SHA-256; o Agent valida a posse pelo ID da conversa, a integridade e o conteúdo extraído antes de preparar o contexto. Arquivos são tratados como dados não confiáveis e nunca são executados. O conteúdo completo é rejeitado quando não cabe no orçamento do contexto.

A métrica da equipe calcula tokens/s com eval_count / eval_duration_ns, agregando as inferências concluídas de forma ponderada. Durante a execução, a interface mostra somente etapas já medidas; no encerramento, mostra o agregado completo da sessão.

### Equipe de desenvolvimento GPU-first (0.31.69)

O pacote cooperativo mantém a ordem de dependência e executa **um especialista por vez**. Com GPU detectada, cada chamada Ollama recebe `num_gpu=-1`, que solicita ao runtime o máximo de camadas que ele estima caberem na VRAM disponível. Nenhum especialista é fixado em CPU; o Nemotron comunitário não recebe mais `num_gpu=0`.

O módulo `gpu_resource_manager.py` lê, sem privilégios elevados, os counters AMDGPU em `/sys/class/drm/card*/device`:
- VRAM total, usada e livre (`mem_info_vram_total`, `mem_info_vram_used`);
- atividade do mecanismo (`gpu_busy_percent`), quando fornecida pelo kernel.

Após cada inferência, o Agent consulta Ollama `GET /api/ps` e registra `size_vram / size` como percentual dos pesos/modelo residente na VRAM. Só então descarrega aquele runner e permite o próximo especialista. Em falhas de geração, tenta também liberar um runner que tenha chegado a ficar residente. A API `/api/ps` documenta `size_vram` como bytes usados em VRAM; o parâmetro `num_gpu=-1` é a seleção automática de máximo offload. Consulte a documentação atual do Ollama antes de alterar a semântica desses parâmetros.

Os três números são deliberadamente distintos:
- **Offload do modelo em VRAM**: fração de `size` que `size_vram` informa para aquele modelo.
- **Ocupação de VRAM**: `mem_info_vram_used / mem_info_vram_total` do dispositivo, incluindo outros processos.
- **Atividade GPU**: `gpu_busy_percent` observado durante a inferência.

O alvo de ocupação de VRAM de 80% é um indicador de planejamento/telemetria, **não uma promessa de 80% de utilização computacional**. Ollama escolhe as camadas em função da memória que julga disponível; modelos, KV cache, workspace e aplicações concorrentes mudam o resultado. Se o offload medido ficar abaixo do alvo, a UI/telemetria deve mostrar o valor real em vez de afirmar que a meta foi alcançada. Se os counters não estiverem disponíveis, o Agent informa telemetria indisponível e mantém a seleção automática do Ollama.

A execução paralela dos cinco modelos permanece desativada: com a RX 5700 XT de 8 GiB, carregar vários pesos completos ao mesmo tempo pode esgotar VRAM e forçar mais camadas para RAM/CPU. A execução sequencial preserva a cadeia de dependências, mede a colocação de cada especialista e descarrega-o antes do seguinte. Paralelismo de sub-tarefas só deve ser habilitado depois de um scheduler medir VRAM livre e provar que os modelos concorrentes cabem juntos.

A validação de software usa counters simulados e contratos de `/api/ps`. A aprovação física exige rodar os cinco modelos no Zyphon e registrar VRAM, GPU busy, `size_vram`, RAM disponível, latência e taxa de tokens de cada especialista.

### Codehub — fundação Git (0.31.48)

O módulo independente `codehub.py` registra checkouts Git escolhidos explicitamente pelo usuário em um SQLite local sob `Agents/ialocal-agent/state/codehub/`. Git continua sendo a fonte de verdade de commits, branches, estado e worktrees; o banco conserva metadados de projeto e eventos append-only. O Codehub não reutiliza nem substitui o Artifact Workspace. O schema SQLite v2 registra o workspace de origem de cada checkpoint e migra automaticamente bancos v1.

A interface permite escolher o checkout principal ou uma worktree gerenciada. O usuário cria uma branch/worktree nova a partir do HEAD do workspace ativo; stage, commit e checkpoint são sempre direcionados ao workspace selecionado. Commits diretos em `main` e `master` são bloqueados nesta versão; crie uma worktree de desenvolvimento antes de registrar commits.

A primeira fatia oferece consulta de estado, branches, histórico e worktrees; stage explícito de caminhos selecionados e commit somente do índice staged. A operação de commit não executa hooks do repositório nesta versão, pois hooks podem executar código arbitrário com os privilégios do Agent. Operações Git controladas também desativam `core.fsmonitor`, desativam diffs externos/textconv e recusam repositórios com drivers `filter.*` configurados.

Checkpoints guardam o commit-base, diffs staged/unstaged e arquivos não rastreados não ignorados. A recuperação é materializada em uma nova worktree destacada; o checkout original não recebe reset nem sobrescrita. Symlinks e arquivos especiais no conjunto não rastreado bloqueiam o checkpoint. Arquivos ignorados pelo Git não são incluídos; a leitura e restauração usam diretórios abertos sem seguir symlinks.

A interface local usa sessão temporária vinculada à origem do navegador. O endpoint `POST /v1/codehub/projects/create` inicializa um repositório Git local com branch inicial e commit README; `POST /v1/codehub/broker/execute` executa uma operação do catálogo somente com grant previamente emitido por código host confiável. O endpoint não emite grants, não amplia permissões e não registra ferramentas no `SAFE_TOOLS`. O token de grant é credencial bearer: não deve ser persistido no navegador, incluído no prompt do modelo ou registrado em logs. Não existe endpoint de shell genérico nem ferramenta Codehub exposta aos agentes.

A linha G0/G1 adiciona uma autoridade de aprovação local com ledger HMAC append-only, pedidos de decisão e painel de aprovação/negar na página CodeHub. O principal atual deriva do UID Unix do Agent e da origem do IAlocal; isso não é autenticação independente de conta nem protege contra XSS na origem confiável ou processos maliciosos sob o mesmo UID. O orquestrador ainda não cria pedidos de aprovação automaticamente, e o modelo continua sem acesso ao Broker. A execução de testes do repositório permanece bloqueada até o Runner isolado passar seus gates.

O G2 adiciona `codehub_tool_adapter.py`, que converte apenas os quatro manifests read-only do Broker para schemas provider-neutral e para o formato de tools do Ollama. O G3 amplia `ollama_chat()` com tool calls não-streaming e histórico `assistant.tool_calls`/`role=tool`, sempre validando a ferramenta contra o subconjunto exposto.

O fluxo explícito de inspeção continua disponível na página CodeHub e mostra modelo, branch, HEAD, Task e chamadas realizadas. O Chat geral também pode acionar as mesmas ferramentas read-only dentro do histórico original da conversa: os resultados retornam ao mesmo ciclo Ollama e a resposta final desse ciclo é exibida no Chat. Não há geração posterior de um resumo separado. Nenhuma ferramenta é registrada em `SAFE_TOOLS`; a política read-only e o Broker permanecem como autoridade.

O protocolo de orçamento agora conta também JSON de tool calls e mensagens `role=tool`. RustingStrata e llama.cpp continuam sem suporte de tool calling confirmado. Não há execução de testes de repositório, escrita, stage ou commit pelo modelo; G5 não foi habilitado. G6 permanece bloqueado até isolamento de Runner e verificação independente.

A fase completa está em [`docs/roadmap/codehub-model-orchestration-phase.md`](../docs/roadmap/codehub-model-orchestration-phase.md); a auditoria G0 está em [`docs/roadmap/codehub-integration-audit-g0.md`](../docs/roadmap/codehub-integration-audit-g0.md). O estado atual é G0 PASS, G1 IN_PROGRESS, G2 IN_PROGRESS, G3 IN_PROGRESS (Ollama não-streaming, read-only), G4 IN_PROGRESS (Task/worktree explícitas) e G7 IN_PROGRESS (UI parcial); G5 não iniciado, G6 bloqueado e G8 não iniciado. A Bridge Browser–Repository continua limitada a C0/C1 somente leitura conforme ADR-0003.

### Adaptive Context & Tool Orchestration (0.31.63)

O Chat resolve contexto CodeHub sem seletor obrigatório. Quando encontra um projeto registrado e uma worktree de desenvolvimento única, limpa e não protegida, o Ollama recebe as ferramentas read-only dentro do histórico original da conversa. Os resultados são devolvidos como mensagens `tool` e o modelo entrega a resposta final no mesmo turno; não há uma segunda geração para resumir uma inspeção separada.

A continuidade conversa→worktree e recibos de tarefa ficam em `Agents/ialocal-agent/state/adaptive-context/`, com diretório 0700 e bancos SQLite 0600. O grafo guarda termos e pesos, não transcrições nem conteúdo dos arquivos.

Em caso de ausência, ambiguidade, worktree suja ou falha, o Chat segue normalmente e não afirma ter consultado o repositório. O tool calling está validado para Ollama; llama.cpp e RustingStrata ainda não estão cobertos. O modelo recebe somente quatro ferramentas read-only: estado do projeto, listar arquivos, ler arquivo e diff. Nenhuma escrita, stage, commit, shell ou execução de testes foi habilitada.

Ao excluir uma conversa, o Agent remove vínculos, recibos e contribuições associativas por `POST /v1/chat/context/forget`. Consulte a [arquitetura de contexto e ferramentas CodeHub](../docs/architecture/adaptive-context-tool-orchestration.md).

### Artifact Workspace (0.31.45)

O módulo independente `artifact_workspace.py` implementa a fundação persistente local dos artefatos colaborativos. Ele mantém manifestos por snapshot, blobs content-addressed por SHA-256, commits e snapshots imutáveis, refs de branches, controle compare-and-swap por hash da revisão-base, lock entre threads/processos (`flock`), recuperação verificável e limites de retenção.

O workspace é criado sob uma raiz explicitamente fornecida pelo runtime, por exemplo `AI/Agents/Teams/<session-id>.artifacts/`. O módulo não expõe caminhos arbitrários, não executa conteúdo gerado e não substitui Git. Os IDs de commit são hashes canônicos internos do workspace, não IDs de objetos Git.

Edições textuais são delegadas ao contrato existente `artifact_editing.py`; nenhuma segunda implementação de `find/replace` foi criada. A versão atual desse contrato aceita nomes de arquivo sem diretórios, portanto `commit_surgical_edits()` rejeita caminhos aninhados até que o editor receba suporte próprio, sem achatar nomes ou alterar arquivos incorretos.

### Fase 2 — Geração progressiva e prévia estática

O runtime de equipes cria um workspace por sessão HTML em `AI/Agents/Teams/<session-id>.artifacts/`. Depois que `run_agent()` recebe uma ação JSON estruturada `artifact_chunk` ou `final`, ele persiste o HTML acumulado em `main` com `expected_head` e `expected_revision`, reabre o snapshot e confirma bytes, SHA-256, commit e revisão antes de notificar a sessão.

Cada recibo atualiza `session.artifact_workspace`, acrescenta um evento `artifact_checkpoint` e incrementa `progress_revision`. O frontend reutiliza a consulta já existente de sessões; não foi criado um canal de streaming paralelo. A notificação acontece depois de a chamada de geração retornar um objeto JSON completo. Tokens parciais dentro de uma resposta JSON ainda não são interpretados como chunks.

`inspect_html_preview()` é um parser estrutural não executável. Um checkpoint sem raiz HTML, body ou conteúdo visível suficiente permanece persistido como `awaiting_structure`, sem ser publicado como prévia. Uma versão renderizável é reaberta do workspace e vinculada ao hash/revisão efetivamente gravados.

A prévia usa `DOMParser` inerte e um iframe com sandbox sem permissões; scripts, handlers `on*`, formulários, frames, links externos e recursos de rede são removidos/bloqueados por CSP. O preview é **estático**: JavaScript gerado não é executado nem existe promessa de comportamento interativo. A inspeção estrutural não é aprovação de segurança ou qualidade do artefato.

Na recuperação de sessão, o Agent reabre o workspace e recompõe a projeção do artefato a partir dos blobs persistidos. Se a geração falhar depois de um checkpoint, a última revisão durável permanece disponível.

**Limites desta fase:** apenas artefatos HTML em `index.html` participam deste fluxo; o transporte continua usando polling de sessão (1,2 s), não SSE/WebSocket; a prévia não executa JavaScript. A integração com edições colaborativas, preview funcional isolado ou outros tipos de artefato exige fases e gates próprios.

### Análise integral de anexos e orçamento de contexto

O Agent consulta os metadados locais do modelo via `POST /api/show` antes de preparar anexos. A janela usada é limitada pela capacidade nativa declarada, pelo orçamento de RAM estimado e por um teto operacional de 16.384 tokens. O cálculo de KV cache é conservador e aproximado; quando metadados suficientes não estão disponíveis, o Agent retorna ao limite de 4.096 tokens.

Anexos pequenos são enviados integralmente quando cabem no orçamento. Quando um anexo textual grande excede o orçamento, o Agent usa Deep Inspection: indexa o original em fluxo, recupera segmentos com locators e informa cobertura parcial do contexto do modelo. Nenhum conteúdo é truncado silenciosamente. O índice integral do original não prova que o modelo recebeu ou compreendeu todo o documento.

 
### Deep Inspection e recuperação lexical (0.26.0)

Quando um anexo textual excede o orçamento de Full Context, o Agent pode indexar o original em blocos de 16 KiB usando acesso binário em fluxo. O índice SQLite guarda offsets de bytes/linhas, SHA-256 por bloco, contagem de tokens e filtros Bloom; ele não mantém uma segunda cópia integral do documento.

- O índice é versionado por processador e vinculado ao SHA-256, tamanho, inode e metadados do arquivo original.
- O processamento confirma cobertura do arquivo original, valida UTF-8 e hash, persiste checkpoints em lotes e retoma a partir do último intervalo verificado após uma interrupção.
- A busca lexical usa filtros Bloom para candidatos e reranking exato por frequência/IDF. Somente segmentos selecionados são relidos da fonte original e enviados ao modelo.
- Cada segmento incluído mantém locator de bytes/linhas, SHA-256 do chunk e SHA-256 do trecho; em PDF/Office/imagens, os offsets são do texto extraído. A resposta informa `coverage=partial` e distingue índice integral de contexto parcial; isso não equivale a afirmar compreensão integral do modelo.
- A recuperação semântica local de anexos usa embeddings Ollama com calibração obrigatória e fallback lexical. Sidecars vetoriais pequenos mantêm busca exata; coleções maiores usam HNSW opcional; sem ANN, a busca exata fica limitada a 1.024 vetores e acima disso o sistema recua para lexical.
- Arquivos JSON/CSV acima de 1 MiB continuam bloqueados nesta etapa, pois seus validadores estruturais ainda não operam em streaming. PDF, DOCX, XLSX, PPTX e imagens agora passam por extração local de texto e entram no mesmo índice lexical/semântico; seus locators indicam offsets no texto extraído. Áudio e vídeo continuam fora dos processadores de anexos implementados.

O progresso de indexação é emitido no stream do chat como etapa operacional observada. O índice é dado derivado e pode ser reconstruído a partir do original; nunca substitui o arquivo-fonte nem funciona como autorização ou instrução.

## O que inventaria

- CPU, arquitetura, threads e memória RAM/swap;
- snapshots rápidos de CPU, RAM e GPU via `GET /v1/hardware`, sem varredura de discos, caches ou modelos;
- telemetria de uso do processador por delta de `/proc/stat`, RAM baseada em `MemAvailable`, utilização da GPU e temperatura por NVIDIA SMI ou hwmon via `GET /v1/telemetry/resources`; sensores indisponíveis retornam nulo em vez de valores artificiais;
- VRAM total/usada/livre e utilização da GPU quando o driver expõe esses sensores;
- GPUs NVIDIA (via `nvidia-smi`) e GPUs expostas em `/sys/class/drm` (AMD/Intel);
- discos e partições via `lsblk`;
- executores conhecidos por binários no `PATH` e aplicações Flatpak;
- modelos do Ollama via API quando o servidor responde e via manifests quando está desligado;
- modelos em cache do Hugging Face;
- arquivos de modelo em diretórios conhecidos (`.gguf`, `.safetensors`, `.onnx`, `.pt`, `.pth`, `.ggml`, `.model`);
- algumas bibliotecas Python instaladas no mesmo interpretador do agente.

A busca é intencionalmente limitada a caminhos conhecidos. Não percorre todo o disco, não lê o conteúdo dos pesos e não tenta descobrir modelos em diretórios arbitrários. O resultado informa os limites da varredura.

## Instalação rápida (Linux com systemd)

Revise o código deste diretório e execute no terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent/install.sh | bash
```

O instalador:
- instala o Ollama pela fonte oficial somente quando ele ainda não existe;
- preserva um serviço global do Ollama já existente;
- quando não há serviço global, cria e habilita `ollama.service` no systemd do usuário;
- prepara automaticamente a árvore de diretórios do IAlocal;
- seleciona um diretório de modelos já existente quando reconhece o armazenamento SSD do IAlocal;
- registra modelos Ollama existentes em `Providers/<fabricante>/<família>/<modelo>/model.json`;
- prepara `AI/Agents/Registry`, `AI/Agents/Instances` e `AI/Agents/Teams` para a equipe autônoma; os cinco papéis são internos ao runtime e a interface expõe somente a conversa compartilhada.

Por padrão, o workspace fica em `/mnt/AILocal/AI` quando `/mnt/AILocal` existe e permite escrita; caso contrário, usa `$XDG_DATA_HOME/ialocal/AI` (normalmente `~/.local/share/ialocal/AI`). É possível escolher outro caminho absoluto com `IALOCAL_AI_ROOT=/caminho` antes do comando de instalação.

A árvore de dados inclui `Agents/Registry` para as identidades internas, `Agents/Instances` para o estado técnico da execução e `Agents/Teams` para o histórico compartilhado de planos, relatórios, revisões e sínteses, além de `Backups`, `Caches/HuggingFace`, `Catalog`, `Datasets`, `Embeddings`, `Environments`, `Executors/Ollama/{models,config,logs}`, `Executors/TTS/`, `Executors/Image/`, `Models/Downloads/{TTS,Image}`, `Models/Registry/{TTS,Image}`, `Environments/{TTS,Image,MediaDownloader}`, `Caches/PyTorch`, `FineTuning`, `Logs`, `Memory/AI-Memory` e `Providers`.

**Os pesos continuam sob controle do Ollama** em seu armazenamento compartilhado e content-addressed. `Providers/` contém apenas identidade e metadados por fabricante/família/modelo; não duplica os arquivos grandes. Modelos instalados posteriormente pela Loja também recebem seu registro automaticamente. Nenhum peso ou arquivo existente é movido ou apagado pelo instalador.

A criação do serviço do usuário e a instalação do agente não exigem root. A instalação oficial do Ollama pode solicitar autorização administrativa. O instalador nunca encerra um processo Ollama iniciado manualmente.

Depois abra a página **Configuração** do site para conferir os serviços. O navegador pode solicitar permissão de acesso à rede local/loopback.

Na versão 0.29.8, a página **Configuração → Ambiente** consulta o Environment Provisioner. Ele lê o manifesto versionado, verifica linguagens/toolchains e mostra recomendações de pacotes para a distribuição local. O diagnóstico é read-only: não executa comandos de pacote, não instala PyTorch/ComfyUI, não altera drivers e não baixa pesos. Consulte [docs/environment-provisioning.md](../docs/environment-provisioning.md) para os perfis e critérios de aceitação.

## Catálogo universal de modelos

A versão 0.25.0 inclui um catálogo de modelos de publicadores oficiais reconhecidos por uma allowlist explícita. O banco SQLite é criado em
`$IALOCAL_AI_ROOT/Catalog/universal-model-catalog.sqlite3` (padrão: `~/.local/share/ialocal/AI/Catalog/`).

A coleta oficial usa o Hugging Face Hub e aceita namespaces de organizações reconhecidas na allowlist do agente (por exemplo: Qwen, Google, Meta/Llama, DeepSeek, Stability AI e Black Forest Labs), além de repositórios individuais exatos revisados explicitamente. O namespace do repositório e o campo author precisam corresponder. Contas comunitárias e nomes que apenas imitam fabricantes são rejeitados. O repositório upstream exato `hexgrad/Kokoro-82M` é incluído por allowlist de modelo, sem liberar outros repositórios da conta `hexgrad`. Civitai permanece fora da coleta oficial porque o payload público atualmente usado não fornece evidência confiável suficiente para certificar a identidade institucional do publicador.

O registro `hexgrad/Kokoro-82M` é classificado como `text-to-speech`, informa 82M parâmetros, licença Apache-2.0, arquitetura StyleTTS 2 + ISTFTNet e detecta os 54 voice packs publicados (incluindo pt-BR). O arquivo `.pth` upstream permanece separado do pacote executável local: para CPU/Vulkan validado pelo instalador de voz, use a entrada Kokoro Q8_0 da Loja de mídia (`simonfxr/kokoro.cpp-GGUF` + voice pack). O catálogo universal não marca o checkpoint upstream como runtime `kokoro.cpp` nem como backend GPU validado.

A coleta é exclusivamente de metadados. Ela não baixa pesos, não executa código remoto e não tenta contornar repositórios gated. As requisições respeitam proxies do sistema, validam origem HTTPS, host, porta e caminho da API, e rejeitam redirecionamentos para outros destinos. Repositórios que exigem autenticação podem ser catalogados somente quando os metadados públicos estiverem disponíveis; conteúdo privado não é enumerado.

Endpoints locais:
- `GET /v1/catalog/status` — totais, distribuição por categoria, fontes e execuções recentes.
- `GET /v1/catalog/models?q=texto&category=text-generation&limit=50&offset=0` — consulta paginada.
- `POST /v1/catalog/scan` — inicia coleta em segundo plano. Exemplo: `{"sources":["huggingface"],"max_records":0}`. O valor `0` percorre todas as páginas públicas disponíveis.
- `GET /v1/catalog/jobs/<job_id>` — consulta uma execução.

Somente registros com metadata oficial reconhecida são exibidos pela API do catálogo; registros comunitários antigos permanecem preservados no SQLite, mas ficam ocultos da Loja. Cada página é gravada em transação SQLite e o cursor é persistido após cada página. Se a execução for interrompida, uma nova coleta retoma a fonte incompleta do último cursor salvo. Modelos são identificados pela combinação da fonte e do ID original, evitando duplicação dentro da mesma fonte; publicações em fontes diferentes permanecem relacionadas por seus identificadores de origem.

Requisitos de RAM/VRAM/CPU/GPU não são apresentados como dados oficiais quando não há publicação explícita. A coleta solicita `fetch_config=true` ao Hugging Face (o sinalizador `full=true` não inclui `config.json`) e usa, nesta ordem, contagens de parâmetros do metadado Safetensors, `num_parameters` do config e fórmulas estruturais limitadas a encoders BERT/RoBERTa/XLM-R e decoders Llama/Mistral/Qwen/Gemma/Phi/Mixtral quando as dimensões públicas são suficientes. Para estimar memória, usa precisão declarada no Safetensors ou no config; quando ausente, declara a hipótese FP16 no método. Esses resultados recebem confiança `estimated`, mostram RAM/VRAM aproximadas e mantêm o backend como não verificado. A estimativa não comprova carregamento ou inferência, e lote, contexto, runtime e concorrência podem elevar o consumo. Arquivos do Hugging Face sem tamanho explícito permanecem sem tamanho.

Para executar a coleta diretamente no host:
```bash
python3 agent/universal_model_catalog.py --root "$IALOCAL_AI_ROOT" --scan --sources huggingface --max-records 0
```

A primeira execução completa pode levar bastante tempo e está sujeita aos limites das fontes. A loja deve consultar o agente local, não acessar as APIs externas diretamente.

## Downloads de modelos especializados

A versão 0.21.0 adiciona downloads de snapshots Hugging Face para os modelos explicitamente allowlisted na Loja. O instalador prepara o ambiente isolado `Environments/MediaDownloader`; o agente não instala as dependências de inferência de TTS ou imagem nesse ambiente.

- Pesos TTS: `Models/Downloads/TTS/<modelo>/`
- Pesos de imagem: `Models/Downloads/Image/<modelo>/`
- Recibos de download: `Models/Registry/TTS/` e `Models/Registry/Image/`
- Cache Hub: `Caches/HuggingFace/`
- Estado e logs dos trabalhos: `Catalog/media-downloads/`

O agente consulta a revisão e o tamanho publicados antes de iniciar, exige espaço livre adicional, limita cada snapshot a 100 GiB e permite no máximo dois downloads simultâneos. A revisão fica fixada durante o trabalho. Os arquivos parciais não são apagados após interrupção; uma nova tentativa usa o cache local do Hugging Face para reutilizar o que já foi obtido. O estado persistido não inclui o token.

O token Hugging Face é opcional e só é necessário para repositórios gated ou privados aos quais o usuário já tenha acesso. O agente não aceita URLs livres: a interface envia apenas um identificador de modelo que precisa existir no manifesto interno. Piper e eSpeak NG permanecem com links para suas fontes porque Piper requer a seleção de uma voz/idioma e eSpeak NG é software de sistema, não um snapshot de pesos.

**Download não é instalação nem ativação.** O snapshot fica na pasta de staging e recebe um recibo com `activated: false`. Dependências de runtime, adaptação para AMD/Vulkan, compatibilidade de hardware e ativação no executor são etapas separadas e ainda não são executadas por este fluxo.

Endpoints locais adicionais:
- `GET /v1/models/media/downloads` — lista os trabalhos recentes.
- `GET /v1/models/media/downloads/<job_id>` — consulta progresso/estado.
- `POST /v1/models/media/download` — inicia um download allowlisted.
- `POST /v1/models/media/cancel` — cancela um trabalho.

## Preferências persistentes do IAlocal

As preferências da interface não dependem mais exclusivamente do armazenamento do navegador. Quando o IAlocal Agent está instalado, ele cria e mantém:

`$IALOCAL_AI_ROOT/Agents/ialocal-agent/config/preferences.json`

No caminho padrão, isso fica dentro do workspace do IAlocal em `/mnt/AILocal/AI` quando esse volume está configurado; caso contrário, em `~/.local/share/ialocal/AI`. A pasta `config/` recebe permissões `0700` e o arquivo de preferências `0600`. As gravações são atômicas e uma configuração JSON corrompida é preservada em um backup antes de ser substituída.

Preferências persistidas atualmente:
- tamanho da fonte do Chat (12–20 px);
- modo Think ativado/desativado;
- preferência de manter a barra lateral expandida;
- limite de potência desejado da AMDGPU (30–100% do máximo informado pelo driver; `null` significa que o usuário ainda não definiu uma política).

Na primeira conexão após a atualização do Agent, os valores antigos dessas preferências no navegador são migrados para o arquivo do computador quando ainda não existe um arquivo de configurações. Depois disso, o arquivo local do Agent é a fonte principal e as preferências acompanham o usuário entre navegadores que se conectem ao mesmo Agent.

Histórico de conversas, biblioteca de arquivos gerados e inventário temporário continuam em seus armazenamentos próprios; eles não são misturados ao arquivo de preferências.

Endpoints:
- `GET /v1/settings/preferences` — lê preferências, caminho e estado do arquivo.
- `POST /v1/settings/preferences` — atualiza parcialmente as preferências validadas.

## API local

- Bind: `127.0.0.1:47653` (não escuta na rede LAN)
- `GET /health`
- `GET /v1/update/check` consulta o SHA atual de `main` e compara com o último commit instalado.
- `GET /v1/update/status` informa o estado persistido da última atualização.
- `POST /v1/update/apply` agenda a instalação do SHA de 40 caracteres que acabou de ser verificado; não aceita URLs, comandos ou branches enviados pelo navegador.

### Atualização integrada

Na página **Configuração → Atualizações do IAlocal**, o usuário pode verificar o commit mais recente e confirmar sua instalação. O agente revalida o SHA antes de iniciar, baixa o instalador desse commit exato, valida sua sintaxe, cria backup de `Agents/ialocal-agent/app` e executa o instalador em uma unidade systemd do usuário separada do agente. Isso permite reiniciar o serviço sem interromper o atualizador. Se a instalação falhar, o diretório anterior do agente é restaurado e o serviço é reiniciado. Os pesos Ollama e os dados de memória não fazem parte do backup nem são removidos.

A primeira ativação exige instalar o Agent 0.22.0 pelo comando de instalação uma única vez; versões anteriores não conhecem os endpoints de autoatualização. Depois disso, as atualizações do Agent podem ser feitas pelo botão. A interface hospedada no GitHub Pages continua sendo publicada pelo fluxo de Pages e deve ser recarregada após a publicação.

- `GET /v1/hardware` retorna somente CPU, RAM e GPUs atuais, com timestamp de coleta; é adequado para atualização frequente da Loja.
- `GET /v1/telemetry/resources` fornece amostras leves de CPU/RAM/GPU para atualização em intervalos curtos no Chat e em Agentes, sem varrer discos, modelos ou caches.
- `GET /v1/inventory`
- `GET /v1/chat/models` lista modelos Ollama e modelos GGUF aprovados pelo smoke test no llama.cpp, informando a disponibilidade de cada backend local.
- `POST /v1/models/gguf/runtime/recommend` executa pré-flight CPU/Vulkan e recomenda contexto/perfil adaptativo sem iniciar o modelo.
- A página **Modelos** executa build, recomendação, start, espera por saúde e smoke test após ação explícita; os parâmetros experimentais ficam em **Mostrar detalhes**. A automação não troca nem descarrega outro modelo ativo.
- `GET /v1/setup/status` informa a versão do agente, localização do binário Ollama, estado do runtime e tipo de serviço systemd.
- `POST /v1/runtime` permite somente `start`, `stop` e `restart` da unidade `ollama.service` do usuário; não executa comandos arbitrários nem controla serviços globais.
- `POST /v1/chat` encaminha mensagens limitadas ao modelo Ollama instalado, sem acessar serviços remotos.
- `POST /v1/chat/stream` transmite fragmentos do backend local selecionado como NDJSON: Ollama ou um modelo llama.cpp smoke-tested e ativo.
- `POST /v1/chat/files/stream` transmite o progresso da geração estruturada e entrega os arquivos somente após validação.
- `POST /v1/chat/uploads/init` inicia uma sessão de upload binário retomável para um arquivo textual local.
- `POST /v1/chat/uploads/{id}/chunks/{index}` recebe um fragmento binário (`application/octet-stream`) de até 4 MiB e exige `X-IAlocal-Chunk-SHA256`. Os fragmentos podem chegar fora de ordem; repetição idêntica é idempotente e conflito de conteúdo é rejeitado.
- `GET /v1/chat/uploads/{id}?conversation_id=...` retorna fragmentos recebidos/faltantes e o estado da sessão, sem expor os bytes.
- `POST /v1/chat/uploads/{id}/complete` reconstrói o arquivo em fluxo, verifica cada fragmento e o SHA-256 final, valida UTF-8 e publica o anexo atomicamente. A publicação usa um ID estável para recuperar uma conclusão interrompida sem criar anexos duplicados.
- `POST /v1/chat/uploads/{id}/cancel` remove uma sessão incompleta pertencente à conversa.
  Limites do transporte novo: **100 MiB por arquivo**, **250 MiB reservados por conversa**, até 10 anexos por conversa, fragmentos de 4 MiB e expiração de uploads incompletos após 24 horas; a limpeza é oportunista na próxima inicialização de upload ou consulta à sessão expirada. O Agent reserva espaço para os fragmentos e a reconstrução final coexistirem, além de preservar 256 MiB de margem operacional no volume.
- `POST /v1/chat/attachments/ingest` permanece como caminho de compatibilidade Base64 para Agents/clients antigos: até 8 MiB por arquivo e 12 MiB por body. Não é usado para arquivos grandes.
- `GET /v1/chat/attachments/{id}?conversation_id=...` retorna somente o manifesto e exige a conversa proprietária.
  O armazenamento preserva o original, SHA-256, proveniência e retenção padrão de 7 dias. A seleção ainda aceita somente as extensões textuais allowlisted e exige UTF-8; PDF, DOCX, XLSX, imagens, áudio, vídeo e binários ainda não são processados por este caminho.
  O Context Planner tenta Full Context quando a estimativa conservadora cabe no contexto. Para anexos textuais maiores que 1 MiB, Deep Inspection constrói um índice SQLite sidecar em blocos de 16 KiB, com SHA-256, offsets de bytes/linhas, filtros Bloom compactos e checkpoints a cada 32 blocos. JSON/CSV grandes passam primeiro por validadores estruturais incrementais (blocos de 64 KiB, UTF-8 incremental, limites de complexidade, SHA-256, tamanho e identidade do descritor no EOF); somente o estado `VALIDATED` permite indexação. A busca usa pré-filtro lexical Bloom e re-ranking por frequência/IDF aproximado; recupera até 8 trechos de até 2.400 caracteres, com locator e hashes do trecho/bloco. O original não é reescrito nem truncado. O modelo recebe somente os segmentos recuperados; o índice cobre o original, mas a cobertura do modelo é explicitamente parcial. A indexação informa progresso e retoma de checkpoints persistidos. O índice semântico/embeddings ainda não está ativo; esta etapa é lexical, local e sem dependência externa. Anexar 100 MiB continua significando armazenar o arquivo, não colocar 100 MiB no contexto do modelo.
- Uma única geração com anexos pode executar por vez; requisições concorrentes recebem `attachment_processing_busy`. Chats sem anexos não usam esse slot.
- `POST /v1/chat/attachments/delete` exclui anexos pertencentes à conversa informada; IDs ausentes/expirados são tratados como já removidos.
- `OPTIONS` para CORS preflight
- `POST /v1/models/pull` instala um modelo pelo identificador Ollama validado e transmite o progresso do download.\n- `POST /v1/models/uninstall` remove um modelo identificado pelo inventário local, com confirmação explícita:
  - Ollama: remove o modelo e blobs que não sejam compartilhados.
  - Hugging Face: remove a pasta de cache exata do repositório selecionado.
  - Arquivo local: remove somente o arquivo de pesos selecionado, mantendo metadados e arquivos vizinhos.
- Os demais métodos de alteração continuam bloqueados.

O servidor exige `Origin: https://kaio2571.github.io`, `Host` local esperado e o cabeçalho `X-IAlocal-Client: web-v1`. Não habilite origens arbitrárias. Para desenvolvimento local, configure `IALOCAL_EXTRA_ORIGINS` no ambiente do serviço apenas com uma origem de confiança.

O navegador deve iniciar a conexão após uma ação explícita do usuário. A página usa `targetAddressSpace: "loopback"` para navegadores Chromium que aplicam Local Network Access. O navegador ainda pode mostrar um pedido de permissão; isso é comportamento de segurança esperado.

## Chat local

A página Chat pode usar modelos servidos pelo Ollama ou o GGUF ativo no runtime llama.cpp, desde que este tenha passado pelo smoke test e sua identidade/arquivos continuem íntegros. O agente encaminha mensagens para o Ollama em `127.0.0.1:11434/api/chat` ou para a API OpenAI-compatible local do llama.cpp, sempre em loopback. O pipeline de anexos é compartilhado e independente do backend: validação estrutural, indexação lexical, locators, orçamento de contexto e proveniência são preparados uma vez pelo Agent; em seguida, o contexto selecionado é encaminhado ao backend escolhido. Para llama.cpp, o limite de contexto vem da configuração ativa do runtime e a reserva de saída é aplicada ao campo `max_tokens`; Think e geração estruturada de arquivos permanecem não suportados nesse adapter. Use a página **Configuração** para verificar o runtime e controlar os serviços gerenciados pelo systemd do usuário. Serviços globais já existentes são detectados e preservados, mas não são controlados pelo agente por exigirem privilégios administrativos. O histórico e as referências dos anexos ficam no armazenamento local do navegador; o conteúdo dos arquivos permanece no armazenamento privado do Agent e só é enviado ao backend local selecionado como contexto da conversa. Nada disso é enviado ao GitHub Pages.

## Loja de modelos e biblioteca local

A Loja usa `POST /v1/models/pull` para solicitar ao Ollama local a instalação de um identificador validado e retransmitir o progresso. O agente não aceita URLs, caminhos ou comandos fornecidos pelo navegador. Os arquivos estruturados gerados pelo Chat são reunidos no IndexedDB do navegador; a Biblioteca permite pesquisar, visualizar, baixar e excluir arquivos. O acervo não é enviado ao agente, ao GitHub Pages ou a serviços externos.

## Privacidade e segurança

- O agente vincula o servidor somente a `127.0.0.1`.
- O agente não possui telemetria e não envia dados para a internet.
- O site consulta o agente diretamente no computador; o inventário não é enviado ao GitHub Pages.
- O agente é executado como usuário comum, com sandbox systemd (`ProtectSystem=strict`, `ProtectHome=read-only`, `NoNewPrivileges=yes`). Escrita é liberada somente para raízes explicitamente autorizadas: modelos/cache e os diretórios privados `$IALOCAL_AI_ROOT/Agents/Registry`, `$IALOCAL_AI_ROOT/Agents/Instances` e `$IALOCAL_AI_ROOT/Agents/Teams`. A última pasta guarda planos, relatórios, revisões e sínteses de conversas colaborativas; o diretório pai `Agents` continua fora de `ReadWritePaths`.
- A remoção exige origem, identificador e confirmação compatíveis com um registro recém-coletado pelo agente.
- Ollama: remove manifests e blobs exclusivos; blobs compartilhados são preservados.
- Hugging Face: remove somente a pasta de cache `models--org--repo` selecionada dentro de uma raiz conhecida.
- Arquivos genéricos: remove somente o arquivo de pesos identificado, sem aceitar caminhos do navegador; metadados e arquivos vizinhos são mantidos.
- O chat aceita somente nomes exatos de modelos anunciados pelo Ollama local, até 40 mensagens com papéis `system`, `user` e `assistant`, com limite total de 512 KiB por requisição.
- O agente encaminha a conversa exclusivamente para `127.0.0.1:11434/api/chat`; não aceita URLs, comandos, ferramentas ou destinos de rede informados pelo navegador.
- A API não oferece terminal remoto, comandos arbitrários nem acesso a caminhos arbitrários. O upload de anexos é limitado a formatos textuais allowlisted, IDs gerados pelo agente e armazenamento privado local; não executa conteúdo nem oferece leitura direta por caminho.
- Caminhos e nomes dos modelos podem aparecer na página local; feche a página se não quiser exibi-los na tela.

O cabeçalho de origem e o CORS limitam quais páginas no navegador podem ler o inventário. Isto não é uma fronteira contra malware ou outros processos que já executam sob a mesma conta do usuário.

## Diagnóstico

```bash
systemctl --user status ialocal-agent.service --no-pager
journalctl --user -u ialocal-agent.service -n 50 --no-pager
curl -i http://127.0.0.1:47653/health
```

O `curl` acima pode receber HTTP 403 porque a API exige cabeçalhos do site. Isso não significa que o serviço esteja desligado; use o site autorizado para o fluxo normal.

Para executar um inventário local no terminal (sem servidor):

```bash
python3 ~/.local/share/ialocal-agent/ialocal_agent.py --once
```

## Desinstalação

```bash
curl -fsSL https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent/uninstall.sh | bash
```

A desinstalação remove somente o agente e a unidade systemd. Não remove modelos, datasets, caches ou diretórios pessoais.

## Estado

Preview técnico 0.15.0. Linux com systemd é a primeira plataforma. A instalação, diagnóstico e gerenciamento do runtime Ollama estão disponíveis no site. Instaladores Windows/macOS e controles de runtime para serviços globais ainda serão desenvolvidos.

## Geração estruturada de arquivos

A versão 0.6.0 adicionou o endpoint local `POST /v1/chat/files`. Ele encaminha a solicitação ao Ollama com o parâmetro `format` definido por um JSON Schema que exige `summary` e uma lista de arquivos contendo `filename`, `language` e `content`. O agente valida nomes, quantidade e tamanho do conteúdo antes de devolver os arquivos ao navegador. Os arquivos não são gravados pelo agente no disco: o navegador cria os downloads localmente.

Para atualizar uma instalação existente, execute novamente o instalador oficial do projeto:

```bash
curl -fsSL https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent/install.sh | bash
```

Depois confirme a versão 0.15.0 ou superior na página Configuração.


## Pré-visualização de arquivos HTML gerados

O chat exibe os arquivos gerados e, quando existe HTML, uma pré-visualização ao lado. A prévia é executada em um `iframe` sandbox sem `allow-same-origin`, com política CSP que bloqueia conexões externas, formulários, objetos e frames. Arquivos CSS e JavaScript irmãos referenciados localmente podem ser incorporados à prévia; dependências remotas não são carregadas.


## Ambiente de execução do chat (Agent 0.9.0)

O chat oferece um painel persistente à direita. HTML é renderizado em iframe sandbox; JavaScript isolado pode ser executado nesse painel; arquivos Python podem ser enviados pelo endpoint local POST /v1/runtime/execute.

A execução Python requer Linux com systemd de usuário (systemd-run). Cada execução usa uma unidade transitória com rede privada, ProtectHome=yes, ProtectSystem=strict, NoNewPrivileges=yes, diretório de trabalho temporário privado, limite de memória de 256 MiB, quota de CPU de 50%, limite de 8 segundos e limite de tamanho de arquivo. O código só é executado após o usuário clicar em Executar Python. O endpoint aceita apenas Python, até 64 KiB por execução, e não disponibiliza os arquivos pessoais do usuário ao processo.

O instalador configura RuntimeDirectory=ialocal-agent para manter os diretórios temporários dentro do runtime privado do agente. Linguagens compiladas e outros runtimes não são habilitados automaticamente; cada executor adicional precisa de isolamento e limites próprios.


## Geração sem timeout fixo e feedback de atividade (Agent 0.9.0)

O chat não impõe mais um prazo máximo fixo à geração. O agente usa conexão HTTP sem timeout de leitura configurado para as chamadas de geração ao Ollama; o navegador também não aborta automaticamente solicitações longas. Falhas de conexão, encerramento do runtime, falta de memória e limites de contexto/tokens continuam sendo possíveis. A geração estruturada usa `num_predict: -1` (sem limite fixo de tokens), respeitando os limites de segurança de conteúdo, quantidade de arquivos e tamanho total do agente. Isso não remove limites de contexto, memória, runtime ou interrupções externas.

Durante a solicitação, a interface informa etapas reais do fluxo da aplicação, como preparação, envio ao Ollama e geração de resposta ou arquivos. Essas mensagens indicam o estado conhecido da operação, não uma interpretação interna do raciocínio do modelo.

A atualização é aplicada pelo instalador oficial. Reinicie o serviço do IAlocal Agent após atualizar.


## Streaming e progresso de geração (Agent 0.9.0)

O chat usa os endpoints locais `POST /v1/chat/stream` e `POST /v1/chat/files/stream`, que encaminham o streaming JSON nativo do `/api/chat` do Ollama como eventos NDJSON ao navegador. Respostas de texto aparecem progressivamente. Na geração estruturada, a interface informa o volume de estrutura recebido sem exibir o JSON parcial; os arquivos só aparecem após a conclusão e validação do resultado.

O campo `num_predict: -1` remove o teto fixo de tokens da geração de arquivos segundo a semântica do Ollama. O agente mantém limites de segurança próprios: resposta de até 8 MB, até 12 arquivos, até 1,5 MB por arquivo e até 6 MB no total. Não existe garantia de conclusão quando o modelo entra em repetição, excede contexto/memória ou o processo/runtime é encerrado. O streaming permite observar fragmentos reais recebidos, não o raciocínio interno do modelo.


## Python runtime dependencies and diagnostics (Agent 0.9.1)

The isolated Python executor uses the interpreter's system site-packages while retaining isolated mode (`-I`); it does not disable site initialization with `-S`. This permits system-installed libraries such as Matplotlib to be imported when they are installed for the agent's interpreter. User-site packages and arbitrary `PYTHONPATH` injection remain disabled. The executor sets Matplotlib's non-interactive `Agg` backend and a private writable config directory so plotting code can initialize without an X11/Wayland display. A script that calls `plt.show()` will not open a desktop window in this sandbox; save figures to a file or use a future image-artifact output capability to display them in the browser.

If a Python process exits unsuccessfully without stdout/stderr, the agent returns its exit code and a diagnostic instead of an empty output. Tracebacks from missing dependencies or script errors are preserved for the user.


## Python runtime working directory (Agent 0.9.2)

The executor creates each run's private temporary directory using the system temporary directory (normally `/tmp`), not beneath `XDG_RUNTIME_DIR`. This is required because systemd's `ProtectHome=yes` also restricts access to `/run/user`, where `XDG_RUNTIME_DIR` normally resides. The transient unit keeps `WorkingDirectory` and `ReadWritePaths` scoped to that unique temporary directory; `ProtectHome=yes` remains enabled. An empty execution result with systemd exit status 200 is reported as a CHDIR/working-directory failure.


## Python runtime sandbox — Agent 0.9.3

The agent daemon runs with `PrivateTmp=yes`; its private `/tmp` is not visible to transient units created by the user systemd manager. The Python executor therefore creates per-run directories below the service's shared systemd-managed `RuntimeDirectory`, at `$XDG_RUNTIME_DIR/ialocal-agent`. The directory is owned by the current user and has mode 0700. The transient unit uses `ProtectHome=read-only`, explicitly makes `/home` and `/root` inaccessible, and grants write access only to the per-run directory. Network, device, kernel, filesystem, CPU, memory, process, and isolated-Python restrictions remain enabled.


## Optional sandbox paths — Agent 0.9.4

The executor builds `InaccessiblePaths` from a candidate list but includes only paths that currently exist on the host. This avoids systemd mount-namespace setup failures when optional per-user sockets or directories (for example `$XDG_RUNTIME_DIR/keyring`) are not installed or running. Existing sensitive paths remain inaccessible; absent paths are not created and do not weaken any active restriction.


## Live Python output and targeted repair — Agent 0.10.4

Python execution can stream stdout/stderr fragments to the chat workbench while the sandbox is running. On a non-zero process exit only (not on successful runs or timeouts), the selected local Ollama model receives the original source and bounded error output. It must return up to three exact, unique find/replace patches. Patches are rejected unless each search fragment occurs exactly once, replacement bounds are respected, and the resulting source remains within the execution limit. At most one repair and one validation rerun are performed. The editor is updated only when a patch passes a validation rerun; candidates that fail validation are returned for diagnosis without replacing the original source. Empty patch lists are valid no-fix responses, and Python syntax is checked before rerun. Resource-limit terminations (CPU/wall time) and interactive-input EOF are never sent to automatic repair. No repair inference is performed during successful execution.


### Proteção do executor Python

O executor de Python roda em uma unidade transitória do systemd com limites de defesa em profundidade: 120 segundos de tempo total, quota de CPU de 50%, limite de CPU de 3 segundos, 256 MiB de memória e limite de tarefas. Ao encerrar, o systemd interrompe o cgroup inteiro (KillMode=control-group, SendSIGKILL=yes) para evitar que processos filhos sobrevivam. O painel informa quando o limite de CPU ou de tempo interrompe uma execução. Esses limites também protegem contra loops infinitos acidentais; não dependemos de tentar detectar loops por análise estática.


## Generation watchdog and artifact validation — Agent 0.13.0

Streaming chat and structured file generation are supervised independently of the model. The watchdog interrupts a stream on repeated 192-character blocks repeated four times, a 10-minute total deadline, 90 seconds without response data, or a 2.5-million-character output budget. The Ollama HTTP read timeout also bounds a stalled stream. The chat UI exposes a Cancel action.

Generated Python files are syntax-compiled without execution. HTML files are parsed for document structure and duplicate IDs; inline JavaScript is syntax-checked with Node when available, and high-confidence no-op function bodies and placeholder markers are reported. These are static checks only: they do not prove the application behaves correctly. Findings are shown alongside the generated artifact.

The Python runtime keeps its systemd CPU, memory, task, and 120-second wall-clock constraints. Streamed stdout/stderr is capped at 256 KiB; exceeding it stops the transient systemd unit. Missing imports or system libraries are classified as environment/dependency errors and do not trigger a model-based source repair.


## Gerenciador adaptativo de ventoinhas AMDGPU — Agent 0.31.45

O IAlocal inclui um controlador térmico nativo para placas AMD que expõem `pwm1`, `pwm1_enable` e sensores `temp*_input` pelo `hwmon` do kernel. O serviço `ialocal-gpu-fan.service` é opcional, executado como serviço systemd do usuário, sem root ou capabilities. Ele lê as temperaturas disponíveis (Edge, Junction/Hotspot, memória e sensores rotulados), usa a mais alta como entrada conservadora para a curva e ajusta `pwm1` com subida rápida, descida com histerese e PWM máximo em temperaturas críticas.

Os perfis `quiet`, `balanced` e `cooling` são persistidos em `preferences.json`. O controlador só assume o PWM quando o modo atual é automático (`pwm1_enable=2`), registra o modo anterior e usa exclusivamente `pwm1`; não escreve em `fan1_target` nem altera `fan1_enable`. Ao parar, falhar, perder os sensores, perder a permissão, perder o modo manual ou receber watchdog recovery, o serviço tenta restaurar o modo original (normalmente automático). Se a temperatura deixar de ser legível, o controlador abandona o modo manual em vez de manter um valor fixo.

A instalação atualiza o serviço dedicado, mas não ativa o controle automaticamente. O usuário precisa autorizar a permissão do grupo `ialocal-gpu` pelo helper `configure-gpu-power-permissions.sh`, sair e entrar novamente na sessão para aplicar o grupo e ativar o controlador na Configuração. O helper concede escrita somente a `power1_cap`, `pwm1` e `pwm1_enable` de dispositivos AMDGPU; o serviço permanece sem root, com `ProtectSystem=strict`, `ProtectHome=read-only`, `NoNewPrivileges=yes` e gravação restrita ao arquivo de estado do controlador.

Telemetria e estado são obtidos por `GET /v1/settings/gpu-fan`; ativação, desativação e troca de perfil são solicitadas por `POST /v1/settings/gpu-fan`. Perfis são validados e o estado `enabled` é falso por padrão. A interface usa as leituras reais do driver; não simula controle quando o hwmon não disponibiliza a interface.

## Perfis globais de raciocínio Think

A página Configuração oferece três perfis globais persistidos em `preferences.json`: Normal (2.048 tokens / 10 min), Deep (4.096 tokens / 15 min) e Extended (6.144 tokens / 20 min). O perfil só amplia o orçamento quando Think está ativo. Esses valores são tetos: o Agent cruza cada pedido com o contexto nativo do modelo, a memória disponível, a política AMCS e o limite do backend; a saída permanece limitada a no máximo metade da janela de contexto. Normal é o fallback para instalações antigas ou configurações inválidas.

O watchdog aplica o limite total e de inatividade do perfil. Fragmentos do canal de raciocínio atualizam a atividade sem consumir o orçamento de caracteres da resposta visível. Ollama recebe `think=true` e `num_predict`; llama.cpp recebe `chat_template_kwargs.enable_thinking` e repassa `reasoning_content` quando o template/runtime fornece esse canal; RustingStrata recebe `enable_thinking` e o teto `max_tokens`. O suporte efetivo depende do template de cada modelo; o contexto e a memória podem reduzir o orçamento real.

## GPU power cap and Think mode — Agent 0.14.0

The setup page exposes the AMDGPU hardware power cap when Linux exports the standard hwmon `power1_cap`, `power1_cap_min`, and `power1_cap_max` files. The slider sets a percentage of the driver's maximum supported board-power cap, clamped to the driver's minimum. This is a power-consumption ceiling, not a guaranteed GPU-utilization percentage; a workload can still keep the GPU at 100% utilization under a lower power ceiling.

The selected percentage is persisted in `preferences.json` as `gpu_power_percent`; it is no longer only a transient sysfs write. `GET /v1/settings/gpu` reports both the saved target and the live driver value. When the page is opened or refreshed, the Agent reconciles the live `power1_cap` with the saved target and reapplies it when the driver is writable. If the setting is saved but cannot be applied, the API returns `restore_pending` and the UI distinguishes the saved target from the current hardware value. A new page load retries after permissions are fixed.

The control remains read-only until the user explicitly runs the permission setup helper. It installs a udev rule for AMD hardware (`vendor=0x1002`, hwmon name `amdgpu`) and grants the dedicated `ialocal-gpu` group write access only to `power1_cap` with mode `0660`. It does not change clocks, voltage, or overdrive settings. A new login is required for the supplementary group to reach the user service.

The Agent remains an unprivileged systemd **user** service with `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=read-only`, `ProtectKernelModules=yes`, and `ProtectControlGroups=yes`. Its unit sets `ProtectKernelTunables=no` because that control makes all of `/sys` read-only and defeats the explicitly delegated AMDGPU power-cap permission. This does not grant root or Linux capabilities: with the protection removed, the kernel's ordinary DAC permissions still decide what the service can write, and the udev rule grants this group access only to `power1_cap`. See [systemd.exec(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#ProtectKernelTunables=).

Unsupported drivers report unavailable rather than simulating a limit. The driver may reset its power cap at boot; this implementation restores the saved target when the IAlocal setup page next queries the Agent, not through a privileged boot-time service.

The chat toolbar includes a persistent per-browser Think / Sem Think selector. The agent forwards the boolean `think` field to Ollama's `/api/chat` for both normal chat and structured file generation. Actual reasoning behavior depends on the selected model and its Ollama template support.


## Validação de armazenamento e isolamento por agente (0.17.0)

Antes de instalar, o script valida se o workspace é um diretório real, resolve o caminho canônico, verifica leitura/escrita/travessia, propriedade do usuário, gravação temporária, espaço livre (mínimo de 128 MiB) e montagem do volume quando o destino está em `/mnt/AILocal`. Falhas interrompem a instalação antes da instalação do agente; o instalador não altera permissões nem propriedade automaticamente.

Os cinco papéis da equipe usam identidades internas em `AI/Agents/Registry/`, estado técnico em `AI/Agents/Instances/` e sessões compartilhadas em `AI/Agents/Teams/`. Não há criação ou execução individual de perfis pela interface/API pública. Os pesos do Ollama permanecem em seus armazenamentos próprios e não são copiados para as pastas dos agentes. A atualização do Agent não remove a instalação legada do próprio serviço em `~/.local/share/ialocal-agent/`.


## Síntese de voz Kokoro (0.18.0)

O chat pode reproduzir respostas do assistente usando o serviço Kokoro local. O navegador acessa somente `POST http://127.0.0.1:47653/v1/speech`; o Agent encaminha a solicitação ao Kokoro em `127.0.0.1:47654` e transmite os eventos NDJSON sem armazenar áudio.

Configuração do serviço do Agent:

- `IALOCAL_KOKORO_CLIENT_FILE`: caminho para arquivo local contendo a credencial compartilhada com o servidor Kokoro.
- O arquivo deve pertencer ao usuário do serviço e não conceder permissões a grupo/outros (modo recomendado `0600`).
- A credencial nunca é enviada ao navegador, registrada em logs ou incluída no repositório.
- O proxy aceita somente as vozes `pf_dora`, `pm_alex` e `pm_santa`, texto de até 6.000 caracteres e destino loopback fixo.
- O fluxo de áudio usa NDJSON com amostras mono float32 little-endian e taxa informada por chunk (`sample_rate_hz`).

A interface não inicia síntese automaticamente: cada resposta textual do assistente recebe um controle **Ouvir**. O usuário pode interromper a reprodução; chunks de uma geração cancelada são descartados no navegador. A síntese é feita sob demanda e não persiste áudio no histórico.

O serviço Kokoro permanece independente. O Agent deve ser reiniciado após configurar `IALOCAL_KOKORO_CLIENT_FILE` para carregar a variável de ambiente.


## Instalação, otimização e benchmark de voz

A Loja agora separa quatro estados: **download**, **preparação**, **pronto/ativo** e **baixado sem preparação**. Após um download TTS, o Agent inicia a preparação em segundo plano quando existe um adaptador validado. A barra apresenta a fase atual e progresso observado; etapas sem percentual mensurável aparecem como indeterminadas.

- **Piper Cadu pt-BR:** instala Piper 1.8.0 e ONNX Runtime em um venv isolado (1.32.0 no Python 3.11+; 1.23.2 no Python 3.10), produz candidato ONNX otimizado, valida o arquivo e mede cinco execuções por variante. Só ativa o candidato se ganhar pelo menos 5% na mediana e mantiver a duração do áudio dentro de 5%; caso contrário, mantém o modelo original. O original nunca é sobrescrito.
- **Kokoro 82M Q8:** verifica dependências locais, compila `kokoro.cpp` em Release a partir de commit fixado, executa CTest e compara CPU/Vulkan. Vulkan só é escolhido se realmente for selecionado no runtime e demonstrar pelo menos 5% de ganho medido; sem ferramentas/libs do sistema, o modelo continua baixado e inativo, sem instalar pacotes como root.
- **Qwen3-TTS e outras variantes sem adaptador:** permanecem explicitamente como baixadas, não ativadas. O Agent não inventa compatibilidade nem instala código de inferência sem contrato e testes.
- **Desinstalação:** remove pesos e artefatos otimizados daquele modelo, apaga o runtime somente quando não é compartilhado e mantém caches compartilhados. Se o modelo removido estava ativo, tenta selecionar outro runtime pronto.

APIs locais:
- `GET /v1/models/media/installed` — inventário TTS, estado ativo e benchmark.
- `POST /v1/models/media/prepare` — retoma a preparação para um modelo já baixado.
- `POST /v1/models/media/uninstall` — remove o modelo e os artefatos próprios.
- `GET /v1/models/media/downloads/<job_id>` — também aciona a transição automática para preparação após confirmar o download completo.

O serviço de voz roda sob demanda somente em `127.0.0.1:47655`, com token local protegido e fluxo NDJSON compatível com o botão “Ouvir”. O Agent continua na porta 47653. O runtime não lê, executa nem instala código fornecido pelo repositório de pesos.

**Limitação atual:** preparação automática com benchmark implementada apenas para Piper e Kokoro. Modelos de imagem e modelos de programação seguem seus executores próprios (Diffusers/ComfyUI e Ollama, respectivamente); não são marcados como preparados por este adaptador. Ganhos são específicos ao snapshot/modelo/hardware e não são prometidos antes do benchmark real.


## Recuperação semântica híbrida de anexos

O Deep Inspection mantém a recuperação lexical como fallback determinístico. A busca semântica opcional usa Ollama `/api/embed`, índices SQLite isolados por anexo, janelas-filhas com locators/hash e fusão RRF. A rota fica desligada por padrão (`IALOCAL_SEMANTIC_RETRIEVAL=1` é opt-in).

Antes da primeira utilização, o IAlocal exige uma calibração de relevância vinculada ao digest imutável dos pesos e ao perfil de prefixos de consulta/documento. Sem um registro válido em `$IALOCAL_AI_ROOT/Embeddings/relevance-calibration.json`, a rota semântica falha de forma fechada e o Chat usa a recuperação lexical. Não use limiares de modelos ou digests diferentes.

Para calibrar com seu Ollama local, prepare um JSON de julgamentos humanos com pelo menos 30 pares consulta/trecho, incluindo no mínimo 10 relevantes e 10 irrelevantes. O schema é documentado em [Recuperação híbrida de anexos](../docs/architecture/attachment-hybrid-retrieval.md). Execute:

```bash
python agent/embedding_threshold_calibration.py \\
  --judgments ./judgments.json \\
  --model embeddinggemma:latest \\
  --target-precision 0.95
```

O calibrador mede embeddings reais, exige que a precisão-alvo seja alcançável e grava a política atomicamente com permissão privada. A calibração deve ser refeita quando o digest dos pesos ou o perfil de prefixos mudar. O download do modelo não ativa a recuperação semântica.

A indexação e consulta reutilizam o `adaptive_memory_controller` e a barreira de ciclo de vida já existente. A RAM disponível e o cgroup do Agent são respeitados; RAM e VRAM não são somadas e a VRAM ainda não recebe uma estimativa independente. O modelo de embeddings mantém `keep_alive` limitado (padrão 15 segundos). Cada chamada de embedding adquire a barreira exclusiva somente durante a requisição ao Ollama e a libera entre lotes; assim, geração/troca de modelo não se sobrepõe a uma chamada de embedding, mas o Chat pode executar entre lotes. Se a barreira estiver ocupada ou a admissão falhar, a conversa recua para a recuperação lexical.

Na fusão, somente resultados lexicais com score positivo participam. Pré-visualizações lexicais sem correspondência permanecem fora do ranking. Se duas rotas encontrarem o mesmo chunk, a posição é fundida, mas a janela semântica completa é preservada como conteúdo enviado ao modelo.


### Benchmark de qualidade e recursos RAG no host-alvo

Depois de criar a política de relevância, prepare um corpus JSON com documentos de texto e consultas rotuladas manualmente por `relevant_markers`. Cada marcador deve ser uma frase distintiva presente no trecho esperado. O script aceita até 8 MiB por documento, até 10 documentos e até 1.000 consultas.

Execute no próprio Zyphon:

```bash
python agent/benchmarks/attachment_hybrid_retrieval_benchmark.py \\
  --corpus ./retrieval-corpus.json \\
  --model embeddinggemma:latest \\
  --top-k 8 \\
  --output ./rag-zyphon-report.json
```

O relatório compara as rotas lexical, semântica e híbrida em Precision@K, Recall@K, MRR e nDCG; mede latência P50/P95, tempo de indexação, pico RSS e counters AMD VRAM quando exportados pelo kernel. Os marcadores avaliam somente o corpus fornecido e precisam de revisão humana. Os counters de VRAM ausentes são reportados como indisponíveis. A CI não substitui essa medição no hardware-alvo.


### Project RAG — cobertura, semântica e ANN

O Project RAG captura um SHA Git e indexa os blobs rastreados nesse commit, aplicando também um overlay limitado das alterações staged, não commitadas e dos arquivos novos do worktree. A cobertura agora contabiliza todos os arquivos rastreados e classifica exclusões por diretório, extensão, sensibilidade, tamanho, limites do snapshot, tipo e conteúdo não indexável. O contexto do Chat informa explicitamente quando a cobertura é parcial, inclusive quando a consulta não encontra resultados; uma busca negativa não prova que uma implementação inexiste.

A recuperação lexical BM25 permanece sempre disponível. A recuperação semântica de código e documentação é opcional via `IALOCAL_PROJECT_SEMANTIC_RETRIEVAL=1`, usa o cliente de embeddings local já existente, respeita a admissão de memória e a barreira de ciclo de vida, e combina resultados por RRF. Os vetores são vinculados ao HEAD, ao digest do modelo e ao perfil de embeddings.

Para coleções com pelo menos 64 vetores, o backend `hnswlib` opcional fornece HNSW; coleções menores usam busca exata em SQLite. Sem HNSW, a busca exata permanece limitada a 1.024 vetores e coleções maiores recuam para BM25, evitando varredura vetorial sequencial. HNSW é derivado e reconstruível; SQLite permanece como fonte durável dos vetores.

Calibração semântica exige conjuntos humanos separados para seleção do threshold e validação independente, sem consultas sobrepostas. O threshold só é gravado se atingir a precisão-alvo no conjunto de validação; relatórios incluem intervalo de Wilson de 95%. Políticas antigas sem validação independente são rejeitadas e precisam ser recalibradas.


### Conversation RAG (0.31.81)

O Chat normal persiste transcrições por `conversation_id` em
`Agents/ialocal-agent/state/chat-memory/conversations.sqlite3`. A transcrição é
a fonte de verdade; fragmentos FTS5 e embeddings são índices reconstruíveis.
O histórico enviado ao modelo mantém até 2.048 tokens de mensagens anteriores
(mais a mensagem atual, instruções e evidências explicitamente recuperadas).
A busca do Conversation RAG é acionada somente por referências claras a
lembranças, decisões, configurações ou tarefas anteriores e permanece isolada
na conversa atual. A indexação de embeddings ocorre em worker local que respeita
o lease exclusivo do runtime; falhas de embeddings mantêm a busca lexical e não
interrompem o Chat. Excluir a conversa também apaga a transcrição, os fragmentos
e os vetores associados.


**Segurança de recuperação semântica:** Conversation RAG só habilita similaridade
vetorial quando encontra `conversation-relevance-calibration.json` com threshold
validado em conjunto independente, vinculado ao digest e ao perfil do modelo.
Sem calibração, usa BM25 e não carrega o embedding model. A indexação vetorial
utiliza uma chave derivada de modelo + digest + perfil, evitando misturar vetores
após atualizações do modelo. Consulte `docs/architecture/conversation-memory-rag.md`
para o comando de calibração.

## OpenAI-compatible and MCP interfaces

The current Agent adds an interoperable API surface without replacing native routes or NDJSON streams:

- `GET /v1/models`
- `POST /v1/chat/completions` (text, SSE; client-defined tool schemas forwarded to Ollama in non-streaming requests; execution remains with the API consumer)
- `GET /v1/openapi.json`
- `POST /v1/mcp` (stateless MCP Streamable HTTP 2026-07-28)
- `python agent/ialocal_agent.py --mcp-stdio` (MCP stdio with legacy initialize support)

Model identifiers are dispatched to their actual executor: `llama.cpp:` to managed llama.cpp, `rustingstrata:` to managed RustingStrata, and exact Ollama model IDs to Ollama. Unready models and agent-pack capability entries are not published as inferable models.

The compatibility gateway intentionally rejects unsupported OpenAI fields, multiple completions, function-specific `tool_choice`, streaming tool calls, multimodal message parts, and tool execution on adapters that do not implement it. Tool results must correlate with a preceding assistant `tool_call_id`. This avoids silently claiming full OpenAI parity.

If `IALOCAL_API_KEY` is configured, non-browser clients must provide a Bearer token. The server remains loopback-bound; browser CORS is limited to configured origins. Legacy routes retain their existing client/session policy.

The Hugging Face download path now checks source LFS SHA-256 for model weights and source Git blob SHA-1 only for small non-weight files. A local directory SHA-256 manifest is written only after upstream verification. Local and source integrity are reported as separate facts.

See [OpenAI/MCP gateway and integrity contract](../docs/architecture/openai-mcp-gateway.md).


### IA Engine Workbench e contratos operacionais (0.31.96)

A IA Engine agora possui um Workbench em três colunas: Asset Browser read-only, Execution Graph estrutural e Runtime Inspector com as métricas físicas disponíveis. O console de inferência e o profiler identificam explicitamente a ausência de endpoints de sessão/trace; não simulam streaming, tempo por kernel ou potência por execução. O Asset Browser reutiliza inventário de modelos e o registro já existente do Model Studio; adapters, kernels e checkpoints permanecem sem registry operacional.

O Model Studio emite uma `DatasetRevisionRef` baseada no SHA-256 do conteúdo armazenado e disponibiliza amostras como `CanonicalSample`, reaproveitando o JSONL já normalizado. A revisão descreve apenas o split `train`, sem inventar particionamento de validação/teste.

Os contratos tipados possuem codec JSON canônico `to_dict()/from_dict()/to_json()`. A cadeia de `EngineEvent` normaliza timestamps com timezone para UTC e expõe verificação de continuidade SHA-256. Timestamps sem timezone são rejeitados. A verificação do head esperado é necessária para detectar truncamento do final da cadeia.

O bearer token de lease foi removido. `SQLiteResourceLeaseLedger` mantém epoch monotônico por escopo em banco privado, compartilha o estado entre processos e valida grant, consumidor, proprietário, expiração e epoch em `run_guarded()`. A operação protegida deve ser síncrona e passar por essa fronteira. O ledger não é scheduler e não reserva VRAM fisicamente; nenhum consumidor atual de GPU foi conectado a ele nesta etapa. A telemetria AMDGPU segue read-only.
