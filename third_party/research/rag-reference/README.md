# RAG upstream source reference library

This directory is a **curated, read-only research collection** of selected source files from six mature open-source projects.

## Scope

- 32 implementation files, six upstream root license files, and 15 upstream validation/test/benchmark artifacts.
- Every source is pinned to the upstream commit recorded in `MANIFEST.json`.
- The copied source files are unchanged. Their upstream Git blob identifiers match the identifiers recorded in the manifest.
- The original repository layout is retained below each project folder.
- No source in this directory is imported by IAlocal, linked into a binary, added as a dependency, or executed by tests. This is a reference archive only.

## Projects

| Project | License | Main reference value |
|---|---|---|
| Haystack | Apache-2.0 | BM25, embedding retrieval, parent merging, result joining, reranking |
| LlamaIndex | MIT | query fusion, hierarchical retrieval, semantic splitting, cross-encoder reranking, document summaries |
| Qdrant | Apache-2.0 | Rust BM25, Reciprocal Rank Fusion, score fusion, search flow |
| RAGFlow | Apache-2.0 | agent retrieval, context fitting, search budgets, chunking, hybrid database search |
| Microsoft GraphRAG | MIT | entity/relation extraction, communities, local/global/DRIFT search |
| txtai | Apache-2.0 | hybrid search, embeddings search, graph query, agent abstraction, segmentation |

## Licensing and isolation warning

The current IAlocal root `LICENSE` is GNU GPL version 2 (GPL-2.0-only wording; it does not say "or later"). Apache-2.0 is not compatible with GPL-2-only for combining the code into one derivative work. Therefore, Apache-2.0 snapshots must remain isolated from IAlocal runtime/build targets unless a separate legal and licensing decision is made. MIT-licensed snapshots are generally compatible with GPL-2, but any later incorporation still requires preserving copyright and license notices and checking file-level notices and dependencies.

This folder is intentionally an aggregation of independent, unmodified upstream works, each retaining its own license. Do not remove the per-project `LICENSE` file or upstream copyright headers. Do not copy files into `agent/`, link them, or modify them as IAlocal components based only on this research branch.

Before integrating any code:
1. Confirm the exact source file and its license/header.
2. Check the upstream project's NOTICE files and transitive dependencies.
3. Decide whether to reimplement the idea, use the project as an external process/library, or obtain a compatible licensing basis.
4. Add attribution and modification records.
5. Run the IAlocal benchmark and acceptance gates.

## Integrity

See `MANIFEST.json` for source URLs, upstream commit IDs, original blob SHAs, local paths and the recorded equality of upstream/copied Git blob IDs.


## Validation artifacts

The 15 validation artifacts preserve selected upstream tests and measurement harnesses without modification. They cover Qdrant BM25 measurement, txtai BEIR notebook/helper and hybrid unit tests, Haystack BM25/joiner/auto-merging tests, RAGFlow retrieval/reranking/context-budget tests, GraphRAG extraction/community tests, and LlamaIndex fusion/semantic-splitter tests.

The txtai notebook includes historical output tables for five BEIR datasets. They are upstream recorded outputs, not a new replay by IAlocal. Exact values, limitations, reproduction procedure and acceptance gates are documented in `docs/research/rag-investigation-workplan.md`.

Validation artifacts are a read-only reference archive. They are not imported into IAlocal test targets and are not run by IAlocal CI.
