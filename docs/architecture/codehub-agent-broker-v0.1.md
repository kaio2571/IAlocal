# Codehub Tool Broker — Gate A (0.1.0)

**Status:** prototype integrated on a feature branch; internal service only.  
**Contract:** Agent Platform v0.2.0.  
**Scope:** first implementation of the Codehub protection layer.

## 1. Purpose

Introduce a Codehub-owned tool boundary so a trusted local orchestrator can authorize narrow operations for one agent, task, project and Git development worktree. Git remains the source of truth; the existing Codehub service continues to own repository registration, worktrees, staging, commits and recovery.

This implementation does not connect tools to the generic Agent SAFE_TOOLS list. It does not expose an HTTP endpoint for grant issuance or tool execution. The local orchestrator must call the broker from trusted server-side code and must keep the opaque grant token out of model-visible prompts, logs and browser storage.

## 2. Delivered components

- agent/codehub_broker.py: catalog, minimal task anchor, grant issuance/revocation, authorization, dispatch and append-only invocation events.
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

Filesystem checks reduce path and symlink risks, but this prototype has not yet passed an independent adversarial TOCTOU audit. In particular, replacement of an existing path must receive additional race-focused validation before the broker is treated as a production security boundary. Local processes running as the same OS user remain outside the protection guarantee.

## 6. Explicitly not implemented

This Gate A base does not provide:

- a public or browser-accessible endpoint for grant issuance or tool execution;
- automatic binding from chat messages to Codehub tasks;
- a complete user/session approval ledger or an authenticated identity adapter;
- an OS sandbox, Test Runner or successful isolation attestation;
- PatchProposal/preview/apply receipts;
- PR objects, independent reviews, checks or protected merge service.

Those are later parts of the same Codehub protection-and-PR phase. The broker is a callable internal foundation, not a claim that agents are already autonomously operating on repositories.

## 7. Acceptance evidence

The dedicated tests cover catalog restrictions, real Git worktree binding, read/list scoping, secret-path blocking, grant approval reference for mutation, file creation/replacement hash preconditions, idempotency replay rejection, selected-path staging, commit-only-on-worktree, post-commit grant revocation, traversal, symlink/hardlink rejection, grant revocation, append-only invocation log and stale HEAD rejection.

A green CI run proves only the tests actually executed on that branch and commit. It is not an independent security certification or proof of sandbox isolation.
