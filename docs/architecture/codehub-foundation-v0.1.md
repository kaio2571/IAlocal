# Codehub — fundação Git

**Versão:** 0.1.0  
**Data:** 2026-12-15  
**Estado:** integrado à `main` em 2026-12-15 pela PR #309; CI 7/7 aprovado no HEAD da PR  
**Escopo:** registro de projetos Git locais, observação do repositório, branches/worktrees, commits explícitos e recuperação não destrutiva.

## 1. Objetivo

Adicionar ao IAlocal uma área de desenvolvimento baseada em Git real, com armazenamento de metadados próprio e fronteiras claras em relação ao Artifact Workspace e à Browser–Repository Bridge.

A regra central é: **Git é a fonte de verdade do repositório; SQLite guarda metadados e histórico operacional do Codehub.** O banco não duplica objetos Git, árvores, commits ou arquivos do projeto. A revisão de schema atual é 2; a migração 1→2 acrescenta a referência do workspace de origem aos checkpoints.

## 2. Componentes

| Componente | Responsabilidade |
|---|---|
| agent/codehub.py | Registro de projetos, consultas Git, worktrees, stage/commit e checkpoints |
| codehub.sqlite3 | Metadados de projetos, worktrees, checkpoints e eventos |
| pages/codehub.html | Interface do Codehub |
| assets/codehub.js | Sessão local, integração HTTP e estados da interface |
| assets/codehub.css | Layout responsivo e componentes visuais |
| AgentHandler | Rotas locais de sessão, leitura e operações explicitamente solicitadas |

Banco e dados operacionais ficam sob IALOCAL_AI_ROOT/Agents/ialocal-agent/state/codehub/. O caminho é resolvido em tempo de execução; o módulo não fixa o armazenamento em /mnt/AILocal.

## 3. Modelo de dados e autoridade

- **Project:** identidade local estável, nome e raiz canônica de um checkout selecionado pelo usuário.
- **Repository:** continua sendo o repositório Git no disco; o Codehub não cria uma cópia interna.
- **Worktree:** checkout Git real. A interface permite selecionar o checkout original ou uma worktree gerenciada; stage, commit e checkpoint operam no workspace selecionado. Worktrees de desenvolvimento recebem uma branch nova a partir do HEAD do workspace ativo; worktrees de recuperação são criadas detached a partir do commit-base.
- **Checkpoint:** diretório privado com SHA do commit-base, diff binário do índice, diff binário da árvore de trabalho, arquivo ZIP de arquivos não rastreados elegíveis e manifesto de integridade.
- **Event:** registro append-only de operações do Codehub.

A persistência inicial é uma projeção operacional mínima desses conceitos. A etapa 3.1 adiciona o schema Agent Platform v0.2.0 e um validador estrutural reutilizável, mas o Codehub ainda não serializa estes envelopes no SQLite nem executa autorização pelo Policy Gate. O banco permanece limitado aos metadados e eventos próprios do Codehub; Git continua sendo a fonte de verdade do repositório.

## 4. Fluxos implementados nesta fundação

### 4.1 Registrar projeto

O usuário informa um caminho absoluto e escolhe explicitamente um checkout Git existente. O módulo rejeita caminhos relativos, repositórios bare, subdiretórios de um repositório e raízes inválidas. O projeto é canonicalizado e registrado uma única vez por caminho.

### 4.2 Inspecionar

O Codehub consulta status, branch atual, HEAD, alterações, branches locais, commits recentes e worktrees. O histórico vem do git log; a lista de worktrees vem de git worktree list. Não existe cópia paralela do histórico no SQLite.

### 4.3 Criar branch e worktree

Uma ação explícita cria uma branch nova e uma worktree gerenciada sob a raiz privada do Codehub. O checkout original permanece na branch e no HEAD anteriores. Não há checkout/switch implícito no repositório original.

### 4.4 Stage e commit

O usuário seleciona caminhos específicos para git add. O commit usa somente o índice staged; não executa git add -A ou inclui arquivos não selecionados. A criação de commit é uma ação separada e exige mensagem. Commits diretos em `main` e `master` são bloqueados nesta versão: o usuário deve criar uma worktree de desenvolvimento primeiro. As operações carregam o `worktree_id` selecionado, sem voltar implicitamente ao checkout original.

**Limitação intencional:** hooks do repositório e assinatura GPG não são executados pelo commit do Codehub nesta versão. Hooks são programas executáveis do repositório e poderiam rodar com os privilégios do Agent. O evento e a resposta registram hooks_executed=false. A UI informa essa limitação.

### 4.5 Checkpoint e recuperação

O checkpoint guarda:
- commit-base e branch de origem;
- alterações staged em patch binário;
- alterações unstaged em patch binário;
- arquivos não rastreados e não ignorados, em arquivos regulares, com limite de quantidade/tamanho;
- SHA-256 dos três conteúdos e metadados.

A recuperação cria uma **nova worktree detached** no commit-base, reaplica separadamente staged e unstaged e restaura os arquivos não rastreados. O checkpoint fica vinculado ao `worktree_id` de origem e é listado quando esse workspace está selecionado. O checkout original não recebe reset, checkout, limpeza ou sobrescrita.

Symlinks e tipos especiais no conjunto não rastreado bloqueiam o checkpoint. Arquivos ignorados pelo Git não são incluídos. Corrupção ou divergência dos hashes bloqueia a recuperação.

## 5. Fronteiras de segurança

- O Agent continua vinculado a 127.0.0.1; o HTTP valida Host, Origin e o cabeçalho de cliente já usado pelo produto.
- A UI abre uma sessão temporária vinculada ao Origin aceito; o token fica em memória do navegador, não em URL, prompt ou armazenamento persistente.
- Rotas Codehub são allowlist exata; payloads são pequenos, com campos estritos.
- O executor usa argumentos estruturados e subprocess.run(..., shell=False) com comandos Git fixos e timeout finito. Não existe endpoint de shell genérico.
- Cada chamada Git controlada sobrescreve core.hooksPath para /dev/null e core.fsmonitor=false; diffs desativam external diff e textconv. Drivers filter.* configurados no repositório são recusados. Drivers herdados dos escopos global/sistêmico são neutralizados por argumentos Git explícitos em cada operação, incluindo clean, smudge e process, sem descartar outras preferências benignas do usuário.
- Leitura de arquivos não rastreados e extração de checkpoints percorrem diretórios com descritores e O_NOFOLLOW quando disponível; verificam inode/tamanho/mtime antes/depois da leitura e criam destinos com O_EXCL.
- Caminhos de stage são relativos, normalizados, rejeitam diretórios-pai via symlink e são confinados à raiz registrada.
- Worktrees e checkpoints são criados somente sob diretórios privados gerenciados pelo Codehub.
- O conteúdo do repositório é dado não confiável. README, scripts, comentários, hooks e arquivos de configuração não alteram permissões.
- Nenhuma ferramenta foi adicionada ao catálogo de ferramentas dos agentes; o modelo não pode invocar essas operações.
- Não há operações expostas de clone, fetch, pull, push, merge, rebase, delete, deploy ou execução de testes.

A sessão por Origin é uma proteção da interface local nesta primeira versão, não uma certificação contra comprometimento da própria origem, da conta local ou do host. Os gates adicionais de autenticação, sandbox e verificação independente permanecem pendentes.

## 6. Relação com a Browser–Repository Bridge

A Bridge segue separada e somente leitura no seu MVP. O ADR-0003 mantém C0/C1: status/manifesto, leitura de arquivo/intervalo e busca delimitada, sem escrita, shell, subprocesso ou execução.

As operações mutáveis desta fundação são uma superfície de produto do Codehub, chamada por botões da interface local, com operações Git fixas e escopo de projeto. **Elas não ampliam as capacidades da Bridge e não concedem autoridade aos agentes.**

Uma futura integração de agentes exigirá uma etapa específica de proposta de patch, preview, grants por operação, checkpoint, aprovação, sandbox e verificador independente. Esta fundação não autoriza essa etapa automaticamente.

## 7. Limites e próximos gates

1. Validar o módulo e a recuperação em CI Linux/Python 3.10 e 3.12.
2. Testar concorrência de banco, locks Git, cancelamento e falhas durante criação/restauração de worktree.
3. Ampliar testes negativos para symlink/TOCTOU, nomes de arquivo incomuns, archives malformados, disco cheio e corrupção parcial.
4. Executar a nova interface em navegador nos viewports definidos pelo Roadmap; inspecionar console, teclado, foco, zoom e responsividade.
5. Integrar eventos e referências aos contratos Agent Platform e validar a compatibilidade real.
6. Projetar gestão explícita de worktrees obsoletas e retenção de checkpoints, sem excluir conteúdo automaticamente.
7. Submeter a superfície a revisão de segurança independente antes de qualquer integração com agentes.
8. Integrar os schemas Agent Platform somente por adaptadores explícitos, sem transformar validação estrutural em autorização.
9. Não habilitar PatchApply, execução de comandos ou grants até que Policy Gate, sandbox, aprovação e verificador independente tenham gates próprios aprovados.

A presença deste documento e da interface não equivale a produção, conformidade de segurança, validação WCAG ou ativação de permissões autônomas.
