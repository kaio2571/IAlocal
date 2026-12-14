# Artifact Workspace — backend foundation

**Implementation stage:** Phase 1 (persistent backend) + Phase 2 (progressive generation).  
**Runtime:** Linux / Python 3.10+.  
**Module entry point:** \`agent/artifact_workspace.py\`.

## Scope

This package provides the persistent backend and the progressive HTML checkpoint path used by shared-team sessions. It is integrated with `AgentWorkspace.run_team`, `run_agent()`, persisted session progress and the Agents frontend polling path. It does not execute generated code and does not replace Git repositories used for source development.

The public \`ArtifactWorkspace\` facade composes storage, object, operation, and recovery mixins. This keeps the public interface small while allowing the backend concerns to remain independently testable.

## Storage layout

A workspace is created below the caller-provided root, normally:

\`\`\`text
AI/Agents/Teams/<session-id>.artifacts/
├── manifest.json
├── .workspace.lock
├── blobs/sha256/<prefix>/<sha256>
├── commits/<commit-id>.json
├── branches/<branch-name-hash>.json
└── tmp/
\`\`\`

- \`manifest.json\` records the workspace identity, default branch, limits, and retention policy.
- \`blobs/sha256/\` stores immutable file bytes addressed by SHA-256. Identical file content is stored once per workspace.
- \`commits/\` stores immutable snapshots with parent, author, message, timestamp, and the complete file-to-blob map.
- \`branches/\` stores mutable branch refs. Branch names are stored inside their ref and the path is derived from a digest, not directly from user input.
- \`tmp/\` is reserved for recovery-safe temporary state. Atomic writes stage in the target directory to preserve rename/link semantics.

Commit IDs are SHA-256 digests of canonical workspace commit metadata. They are **not Git object IDs** and must not be described as Git commits.

## Write and concurrency contract

Every branch mutation requires the exact \`expected_head\`. \`expected_revision\` is an additional guard where available; it never substitutes for the head hash. A branch update is accepted only when the current head still equals the caller's precondition.

Writers are serialized by a process-local reentrant lock and Linux \`flock\`. Immutable blobs and commit objects are written before the branch ref. The atomic replacement of the branch ref is the commit's linearization point. A crash before the ref update may leave unreachable objects; it cannot make a partial commit visible. Recovery and pruning handle those objects.

Filesystem directories are private (\`0700\`) and files are created private (\`0600\`). The implementation rejects path traversal, invalid branch names, symlinks in workspace-controlled paths, non-regular files, stale writes, malformed manifests, and corrupted hashes. Writes use temporary files, \`fsync\`, and atomic replacement or immutable hard-link creation.

## Default limits

| Limit | Default |
|---|---:|
| Branches per workspace | 32 |
| Commits per workspace | 2,000 |
| Files per snapshot | 256 |
| Bytes per file | 8 MiB |
| Total bytes per snapshot | 32 MiB |
| Unique blob storage per workspace | 256 MiB |

Limits are persisted in the manifest and reused when the workspace is reopened. Hard ceilings prevent callers from configuring unbounded values.

## Retention and recovery

Automatic deletion is disabled. \`prune_unreachable()\` first verifies the live graph and then removes only commits and blobs not reachable from any branch. It never deletes a branch's live ancestry.

When history must be shortened, \`compact_branch_history()\` is explicit: it creates a new root snapshot containing the current tree, advances the selected branch with compare-and-swap, and makes that branch's prior ancestry eligible for pruning. Other branches may still keep older history reachable. \`delete_branch()\` protects the default branch and requires the exact expected head.

\`recover()\` removes only abandoned \`.tmp-*\` files under the workspace and verifies every reachable commit and blob. It does not silently repair or rewrite corrupted committed data. Corruption is returned as a failure for diagnosis.

## Surgical editing integration

\`commit_surgical_edits()\` delegates all find/replace and patch validation to the existing \`artifact_editing.normalize_artifact_context()\` and \`artifact_editing.apply_surgical_edits()\` implementation. This module does not introduce a second patch engine. The current editing contract accepts flat filenames only; nested paths and binary files are rejected by this adapter rather than flattened or edited incorrectly.

The workspace then commits the resulting tree only if the branch still has the expected head. This ensures that edits calculated against a stale snapshot cannot overwrite a concurrent writer.

## Progressive generation and preview (Phase 2)

For HTML artifact requests, `AgentWorkspace.run_team` creates one workspace below `AgentWorkspace.teams_dir` using the session ID as workspace identity. The workspace begins with an empty immutable root snapshot on `main`; the first generated content is never written directly to the session JSON as the source of truth.

`run_agent()` persists only after receiving a complete structured action object with `action=artifact_chunk` or `action=final`. It appends/merges the chunk into the current HTML buffer, reads the current branch head and revision, and commits the accumulated `index.html` with compare-and-swap preconditions. It then reopens the snapshot and verifies the exact bytes, SHA-256, commit ID and revision before invoking the session callback. A mismatch or storage failure aborts that generation path; the previous durable checkpoint remains intact.

The callback updates `session.artifact_workspace`, records an `artifact_checkpoint` timeline event and increments `progress_revision`. The existing session polling endpoint (1.2-second frontend interval) observes this state; Phase 2 does not add a parallel notification transport. The generation callback receives structured output only after the inference adapter returns the JSON object; it does not reinterpret raw model-token fragments as artifact chunks.

`artifact_validator.inspect_html_preview()` uses Python's non-executing HTML parser to decide whether the persisted snapshot has an HTML root, a body and meaningful visible body structure. A checkpoint that lacks this structure is still durable but remains `awaiting_structure`; it is not exposed as a preview. The previous renderable snapshot is retained separately when a later checkpoint is not renderable.

The browser preview parses markup into an inert `DOMParser` document, strips executable and externally connected markup/attributes, and places the result in an iframe with an empty sandbox attribute and a restrictive Content Security Policy. Scripts, inline event handlers, forms and network-loaded resources are disabled. This is a **static visual preview**, not execution or verification of generated application behavior.

On session reads after an interruption/restart, the Agent reopens the workspace snapshot, verifies blob integrity through the workspace reader, recomputes SHA-256 and rebuilds the response projection from persisted bytes. The session JSON is a projection; the workspace commit is the durable artifact state.

## Phase boundary

Phase 1 and Phase 2 deliver the persistent workspace and progressive HTML checkpoints through the existing session-progress path. Current limits: only `index.html` is checkpointed; there is no SSE/WebSocket channel; previews are static and never execute generated JavaScript; structural renderability is not a security approval or independent quality verdict. Interactive execution, multi-file artifact streams and other media types require separate reviewed phases.
