# Codehub Tool Broker — Gate A (0.1.0)

**Status:** internal broker with session-authenticated local HTTP execution route; not registered as a model tool.  
**Contract:** Agent Platform v0.2.0.  
**Scope:** first implementation of the Codehub protection layer.

## 1. Purpose

Introduce a Codehub-owned tool boundary so a trusted local orchestrator can authorize narrow operations for one agent, task, project and Git development worktree. Git remains the source of truth; the existing Codehub service continues to own repository registration, worktrees, staging, commits and recovery.

This implementation does not connect tools to the generic Agent SAFE_TOOLS list and does not expose grant issuance over HTTP. It now exposes a session-authenticated local route for executing a previously issued grant. The caller must obtain that grant from trusted host code; the route does not create, widen or approve grants. The opaque grant token is a bearer credential and must never enter model-visible prompts, logs or browser storage.

## 1.1 Local HTTP boundary

The Agent exposes two additional fixed POST routes under the existing origin-bound Codehub session:

| Route | Payload | Result |
|---|---|---|
| `/v1/codehub/projects/create` | `parent_path`, `name`, optional `initial_branch` | Creates a local Git repository, writes an initial `README.md` commit and registers the project. |
| `/v1/codehub/broker/execute` | `grant_token`, `tool_id`, `arguments` | Executes exactly one catalog operation using an already-issued grant. |

Both routes require `X-IAlocal-Codehub-Session`, the normal local Agent client header, and an allowed browser origin. Payloads are strict objects: unrecognized fields are rejected. Repository creation requires an existing absolute parent directory, a single safe directory name and a valid Git branch name. The destination is created exclusively with private permissions; Git is initialized without user/system templates and the initial commit is made with hooks and signing disabled for that invocation.

The broker execution endpoint does not issue grants or accept caller-selected capabilities. It reconstructs the Broker against the local Codehub database and invokes the exact `tool_id` with the supplied token and strict arguments. The grant's persisted policy, task/worktree/HEAD binding, expiry, budgets and tool allowlist remain authoritative. The endpoint must not log request bodies or grant tokens.

This HTTP endpoint is an execution transport for a trusted local host caller, not a model tool interface. The broker remains absent from `SAFE_TOOLS`, and no automatic mapping from normal Chat messages to grants is added. A separate CodeHub page action now supports a bounded read-only Ollama inspection task over a selected clean development worktree; it uses the internal adapter/Broker loop and revokes the grant when the task closes. It does not expose mutation tools, execute tests or support streaming tool calls. The local approval verifier is connected, but its current UID+Origin principal is not strong independent account identity; autonomous mutations remain disabled and G1 remains in progress.

## 2. Delivered components

- agent/codehub_broker.py: catalog, minimal task anchor, grant issuance/revocation, authorization, dispatch and append-only invocation events.
- agent/ialocal_agent.py: fixed local HTTP route for executing an existing grant; grant issuance remains host-internal.
- agent/codehub.py: creation and registration of a new local repository, initialized on the requested branch with an initial README commit.
- agent/codehub_tool_adapter.py: provider-neutral conversion of the four active read-only Broker manifests to function-tool schemas; mutating IDs are rejected. The adapter is not registered in SAFE_TOOLS or connected to generation.
- agent/codehub_orchestrator.py: dedicated Host-side Task/worktree orchestrator; it issues a four-call read-only grant, bounds model-visible results against the active context budget, feeds tool results back to Ollama and closes/revokes the task.
- agent/ialocal_agent.py: local HTTP boundary and dependency injection for the CodeHub Task Orchestrator.
- agent/codehub_approval.py: local HMAC approval ledger and Broker verifier callback; its current UID+Origin principal has the documented same-UID/XSS limitations.
- agent/tests/test_codehub_broker.py: integration tests using temporary real Git repositories and real worktrees.
- A separate broker schema revision stored in the existing Codehub SQLite database. The Codehub Git schema remains version 2; the broker migration has its own version table.
- Agent package manifest updated to include the new module.
- CI explicitly runs the broker tests in addition to the complete Agent test suite.

## 3. Tool catalog in Gate A

The initial catalog is intentionally small:

| Tool ID | Capability | Risk | Behavior |
|---|---|---|---|
| codehub.project_status | project.status | read | Reads assigned worktree status and HEAD |
| codehub.list_files | repo.manifest | read | Lists one directory level |
| codehub.read_file | repo.read | read | Reads bounded UTF-8 files |
| codehub.get_diff | repo.diff | read | Returns bounded staged/unstaged diffs |
| codehub.write_file | repo.write | mutate | Creates or replaces a file with an explicit precondition |
| codehub.stage_paths | git.stage | mutate | Stages an explicit list of regular files |
| codehub.create_commit | git.commit | mutate | Commits only the staged index |

There is no shell, model-authored argv, arbitrary process execution, test execution, file deletion, push, PR, review, check or merge tool in this catalog.

`CodehubToolAdapter` translates only `codehub.project_status`, `codehub.list_files`, `codehub.read_file` and `codehub.get_diff`. It rejects all mutation manifests even if a caller attempts to relabel them as read-only. The adapter is an internal G2 component; it does not add names to the Agent `SAFE_TOOLS` allowlist, issue grants or participate in model generation. Broker grants remain the authorization source for every execution.

## 4. Grant lifecycle and authority

1. A trusted local orchestrator creates a task anchor only for a clean, Codehub-managed development worktree.
2. The trusted caller issues an Agent Platform v0.2.0 ExecutionGrant. Mutating tool selections require an approval reference from the trusted caller.
3. The broker generates a random opaque token and persists only its SHA-256 digest. The token is returned only to the trusted caller.
4. Every invocation validates token, grant status, expiry, policy revision, call/byte budgets, tool ID, required capability, allowed operation, task status, worktree identity, branch and current HEAD.
5. A task can have only one live grant. Replaying an operation ID is rejected.
6. Revocation is explicit and audited. Creating a commit advances the task HEAD and automatically revokes the old grant; the orchestrator must issue a fresh grant against the new HEAD.

The broker validates the persisted grant with the canonical Agent Platform v0.2.0 schema. Structural validation is not treated as authentication: caller identity and user approval must already have been established by the trusted host before calling issue_grant.

## 5. Filesystem and Git constraints

- Every task is bound to a Codehub-managed development worktree; the original checkout and main/master cannot receive agent writes.
- Relative paths only; traversal, .git, .codehub, sensitive credential paths, symlink leaves/parents and hard-linked files are rejected in the broker operations.
- Directory traversal and file access use directory/file descriptors with O_NOFOLLOW where the platform provides it. Mount points crossing to a different device are rejected.
- Reads are UTF-8 only and size-bounded; file identity and metadata are checked before and after the read.
- Writes require either must_not_exist=true or the SHA-256 of the exact previous file. Writes use a same-directory temporary file and atomic link/replace operation.
- Staging accepts only explicit regular files, requires a clean Git index, and does not use git add -A.
- Commits require an existing non-protected development branch, only staged regular files, and the existing Codehub commit implementation (which disables repository hooks in this foundation release).
- Invocation logs are append-only. They record grant/task/actor/tool, operation ID, argument digest, result digest, status and duration; raw arguments, grant tokens and file contents are not logged.

Filesystem checks reduce path and symlink risks, but this prototype has not yet passed an independent adversarial TOCTOU audit. Existing-file replacement now serializes Codehub writers with a private per-path interprocess lock, then revalidates inode identity, link count, size, timestamps and SHA-256 immediately before atomic replacement. This prevents concurrent writes that cooperate with the Codehub lock protocol from silently overwriting one another. The lock is advisory: a same-user process that deliberately ignores it can still race the final filesystem operation, so this is not a kernel-enforced compare-and-swap or an independent security certification. Local processes running as the same OS user remain outside the protection guarantee.

## 5.1 Atomic writes and concurrency reservations

- The Agent provisions a private `state/codehub/write-locks/` directory with mode `0700`; lock files are created with `O_NOFOLLOW`, checked as regular single-link files and held with `flock(LOCK_EX)` during the complete compare-and-replace sequence.
- Existing files are read through no-follow descriptors. The Broker validates the original SHA-256 and repeats identity/metadata/hash validation immediately before `os.replace`. New files use atomic no-overwrite linking.
- Grant byte budgets are reserved inside the same `BEGIN IMMEDIATE` transaction that reserves a call. `bytes_reserved` prevents concurrent invocations from spending the same remaining budget. Completion releases the reservation and accounts the measured bytes; expired invocation leases release reservations left by a crashed process.
- Per-tool `resource_limits.max_concurrency` is enforced through active invocation leases in SQLite. The lease timeout is derived from the tool timeout plus a bounded recovery margin.
- The measured byte budget covers file reads, diffs and file writes. Other catalog operations currently reserve zero payload bytes because their current result models do not report a file/diff payload; they remain bounded by their per-tool output limits.

## 5.2 Authenticated approval boundary

A non-empty `approval_ref` is no longer sufficient to authorize mutation. `CodehubToolBroker` accepts an injected `approval_verifier` callback from trusted host code. The callback must authenticate the issuer, validate the explicit user decision/signature and freshness, and return a decision bound to the exact principal, task, project, worktree, HEAD snapshot and approved tool IDs. The Broker checks those bindings and stores the approval ID in an append-only, unique-use ledger in the same transaction that creates the grant. An approval ID cannot be consumed twice.

When no verifier is configured, every mutating grant fails closed with `authenticated_approval_authority_unavailable`. Read-only grants remain available. The G0/G1 integration branch adds `agent/codehub_approval.py`: a local HMAC-signed, append-only decision ledger with one decision per request, a short expiry, and exact principal/task/project/worktree/HEAD/tool binding. The local Agent stores the approval key and ledger under the private CodeHub state root, exposes pending requests to the Origin-bound session, and accepts an explicit approve/deny action. The Broker HTTP transport now injects this verifier.

**Trust limitation:** the current local principal is derived from the Agent process UID and the trusted IAlocal browser Origin; it is not an independent account identity or a cryptographic proof of a physical human gesture. The UI requires an explicit confirmation, but compromised same-origin JavaScript (for example, XSS) or another malicious process running as the same Unix UID is outside this protection boundary. HMAC detects database-only tampering when the key remains private; it does not protect against an attacker who can read the key under the same OS identity. The trusted Task Orchestrator does not yet create approval requests in production. Therefore G1 remains in progress and this adapter must not be represented as strong end-user authentication or as permission for autonomous model mutation.

## 5.3 Read-only model inspection slice

The Agent exposes `GET /v1/codehub/agent/models` and `POST /v1/codehub/agent/inspect` for the explicit CodeHub page action. The request selects a registered project, a managed `development` worktree, an installed Ollama model and a bounded inspection prompt. The Host rejects the original checkout, recovery worktrees, unknown models and extra request fields.

The Host creates a clean Broker Task, issues a grant for exactly `codehub.project_status`, `codehub.list_files`, `codehub.read_file` and `codehub.get_diff`, and keeps the bearer token in server memory. `CodehubToolAdapter` maps provider function names to Broker IDs; `ollama_chat()` validates the function definitions, returned calls and tool-result history. The loop permits at most four calls and five model rounds, caps file reads and model-visible diffs, bounds each result payload, and closes the Task while revoking its grant. Tool results are treated as untrusted repository data and are never authority.

This is an explicit, read-only inspection path. It is not the normal Chat tool router, does not add CodeHub to `SAFE_TOOLS`, does not write/stage/commit, does not execute repository tests and currently supports only Ollama non-streaming tool calls. RustingStrata/llama.cpp capability remains unknown or unsupported until separately tested. The shared context budget estimator counts assistant tool-call JSON and tool-result messages.

## 6. Explicitly not implemented

This Gate A base does not provide:

- an HTTP endpoint for grant issuance; grants remain host-internal;
- automatic intent routing from ordinary Chat messages to Codehub tasks; the page-level read-only inspection slice is explicit and scoped;
- registration of Codehub operations in the model-facing SAFE_TOOLS catalog;
- a complete user/session approval ledger or an authenticated identity adapter;
- an OS sandbox, Test Runner or successful isolation attestation;
- PatchProposal/preview/apply receipts;
- PR objects, independent reviews, checks or protected merge service.

Those are later parts of the same Codehub protection-and-PR phase. The local HTTP route makes pre-authorized broker execution reachable to trusted host code, but it does not provide model autonomy or complete end-user authentication.

A integração futura do Broker ao ciclo de geração do modelo está especificada em [`docs/roadmap/codehub-model-orchestration-phase.md`](../roadmap/codehub-model-orchestration-phase.md). Até que os gates dessa fase sejam implementados e aprovados, o Broker continua sendo uma fronteira interna de execução pré-autorizada, não uma ferramenta disponível ao modelo.

## 7. Acceptance evidence

The dedicated tests cover catalog restrictions, real Git worktree binding, read/list scoping, secret-path blocking, trusted approval verifier fail-closed behavior, approval scope binding and single-use consumption, file creation/replacement hash preconditions, concurrent compare-and-replace, byte-budget reservation under concurrent reads, per-tool concurrency limits, idempotency replay rejection, selected-path staging, commit-only-on-worktree, post-commit grant revocation, traversal, symlink/hardlink rejection, grant revocation, append-only invocation log and stale HEAD rejection.

A green CI run proves only the tests actually executed on that branch and commit. It is not an independent security certification or proof of sandbox isolation.
