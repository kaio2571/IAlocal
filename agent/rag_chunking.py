# SPDX-License-Identifier: GPL-2.0-only
"""Structure-aware / AST code chunking and Contextual Retrieval header enrichment.

Implements two research-backed indexing techniques using Python 3.10+ stdlib only:
1. Structure-Aware / AST Chunking (cAST / Structure-Aware Code RAG):
   - Python (.py): stdlib 'ast' splits by top-level functions, async functions,
     classes, and large methods (preserving decorators, docstrings, parent class
     context, and exact 1-based line ranges), with safe fallback on syntax errors.
   - JS/TS/Rust/Go/C-family: structural declaration boundary splitting with overlap.
   - Markdown/RST: heading-hierarchy-aware splitting preserving section path.
2. Contextual Retrieval Header Enrichment (Anthropic, 2024):
   - Deterministic, zero-LLM-cost structural context header prepended to indexed
     chunks so both BM25 and embeddings disambiguate short/isolated chunks.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Any

DEFAULT_MAX_CHUNK_CHARS = 2800
DEFAULT_OVERLAP_LINES = 3

_EXT_TO_LANG: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".rs": "rust",
    ".go": "go",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".rb": "ruby",
    ".php": "php",
    ".sh": "bash",
    ".bash": "bash",
    ".md": "markdown",
    ".rst": "rst",
    ".sql": "sql",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
}

_STRUCTURAL_BOUNDARY_RE = re.compile(
    r"^\s*(?:"
    r"(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|"
    r"(?:export\s+)?(?:abstract\s+)?(?:class|interface|type|enum)\s+([A-Za-z_$][\w$]*)|"
    r"(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_][\w]*)|"
    r"(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait|impl|mod)\s+([A-Za-z_][\w<>: ]*)|"
    r"func\s+(?:\([^)]+\)\s*)?([A-Za-z_][\w]*)|"
    r"def\s+([A-Za-z_][\w]*)"
    r")\b"
)

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

def detect_language(path: str) -> str:
    ext = Path(str(path or "")).suffix.lower()
    return _EXT_TO_LANG.get(ext, ext.lstrip(".") or "text")


def build_contextual_header(
    *,
    path: str,
    language: str,
    symbol: str,
    line_start: int,
    line_end: int,
) -> str:
    """Build a deterministic Contextual Retrieval header (Anthropic, 2024)."""
    clean_symbol = " ".join(str(symbol or "module").split())[:140]
    return (
        f"[Contexto: {path} | lang={language} | symbol={clean_symbol} "
        f"| lines={line_start}-{line_end}]"
    )


def _line_chunks(
    lines: list[str],
    *,
    start_line_no: int,
    max_chunk_chars: int,
    overlap_lines: int,
    symbol: str,
) -> list[dict[str, Any]]:
    """Fallback line-boundary chunker with configurable overlap."""
    chunks: list[dict[str, Any]] = []
    cursor = 0
    total = len(lines)
    while cursor < total:
        end = cursor
        size = 0
        while end < total:
            line_len = len(lines[end]) + 1
            if end > cursor and size + line_len > max_chunk_chars:
                break
            if line_len > max_chunk_chars:
                break
            size += line_len
            end += 1
        if end == cursor:
            single = lines[cursor]
            for offset in range(0, len(single), max_chunk_chars):
                piece = single[offset : offset + max_chunk_chars].strip()
                if piece:
                    chunks.append({
                        "line_start": start_line_no + cursor,
                        "line_end": start_line_no + cursor,
                        "symbol": symbol,
                        "content": piece,
                    })
            cursor += 1
            continue
        piece = "\n".join(lines[cursor:end]).strip()
        if piece:
            chunks.append({
                "line_start": start_line_no + cursor,
                "line_end": start_line_no + end - 1,
                "symbol": symbol,
                "content": piece,
            })
        if end >= total:
            break
        step = max(1, (end - cursor) - max(0, overlap_lines))
        cursor = cursor + step
    return chunks


def _node_start_line(node: ast.AST) -> int:
    lineno = int(getattr(node, "lineno", 1) or 1)
    decorators = getattr(node, "decorator_list", None) or []
    if decorators:
        deco_lines = [int(getattr(d, "lineno", lineno) or lineno) for d in decorators]
        return min([lineno, *deco_lines])
    return lineno


def _chunk_python_ast(
    lines: list[str],
    content: str,
    *,
    max_chunk_chars: int,
    overlap_lines: int,
) -> list[dict[str, Any]] | None:
    """Split Python source by AST classes, functions, and methods."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return None
    if not tree.body:
        return None

    spans: list[tuple[int, int, str]] = []
    covered_until = 0

    for node in tree.body:
        start = _node_start_line(node)
        end = int(getattr(node, "end_lineno", start) or start)
        if start > covered_until + 1:
            preamble = "\n".join(lines[covered_until : start - 1]).strip()
            if preamble:
                spans.append((covered_until + 1, start - 1, "module"))

        if isinstance(node, ast.ClassDef):
            class_text = "\n".join(lines[start - 1 : end])
            if len(class_text) <= max_chunk_chars:
                spans.append((start, end, f"class {node.name}"))
            else:
                # Split large class into header + individual methods
                method_nodes = [
                    child
                    for child in node.body
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                if not method_nodes:
                    spans.append((start, end, f"class {node.name}"))
                else:
                    # Preserve every class-body line, including constants, decorators,
                    # comments and assignments between methods. A methods-only split
                    # silently drops those gaps from the index.
                    cursor = start
                    for method in method_nodes:
                        m_start = _node_start_line(method)
                        m_end = int(getattr(method, "end_lineno", m_start) or m_start)
                        if m_start > cursor:
                            spans.append((cursor, m_start - 1, f"class {node.name} (members)"))
                        spans.append((m_start, m_end, f"class {node.name}.{method.name}"))
                        cursor = max(cursor, m_end + 1)
                    if cursor <= end:
                        spans.append((cursor, end, f"class {node.name} (members)"))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            spans.append((start, end, f"{prefix} {node.name}"))
        else:
            spans.append((start, end, "module"))
        covered_until = max(covered_until, end)

    if covered_until < len(lines):
        tail = "\n".join(lines[covered_until:]).strip()
        if tail:
            spans.append((covered_until + 1, len(lines), "module"))

    # Merge tiny adjacent module-level spans so imports/constants stay together
    merged: list[tuple[int, int, str]] = []
    for start, end, symbol in spans:
        if (
            merged
            and merged[-1][2] == "module"
            and symbol == "module"
            and len("\n".join(lines[merged[-1][0] - 1 : end])) <= max_chunk_chars
        ):
            merged[-1] = (merged[-1][0], end, "module")
        else:
            merged.append((start, end, symbol))

    chunks: list[dict[str, Any]] = []
    for start, end, symbol in merged:
        block_lines = lines[start - 1 : end]
        block_text = "\n".join(block_lines).strip()
        if not block_text:
            continue
        if len(block_text) <= max_chunk_chars:
            chunks.append({
                "line_start": start,
                "line_end": end,
                "symbol": symbol,
                "content": block_text,
            })
        else:
            chunks.extend(
                _line_chunks(
                    block_lines,
                    start_line_no=start,
                    max_chunk_chars=max_chunk_chars,
                    overlap_lines=overlap_lines,
                    symbol=symbol,
                )
            )
    return chunks


def _chunk_markdown(
    lines: list[str],
    *,
    max_chunk_chars: int,
    overlap_lines: int,
) -> list[dict[str, Any]]:
    """Split Markdown preserving heading hierarchy (H1 > H2 > H3)."""
    sections: list[tuple[int, int, str]] = []
    heading_stack: list[tuple[int, str]] = []
    section_start = 0
    current_label = "document"

    for idx, line in enumerate(lines):
        match = _MD_HEADING_RE.match(line)
        if match:
            if idx > section_start:
                sections.append((section_start, idx - 1, current_label))
            level = len(match.group(1))
            title = match.group(2).strip()
            heading_stack = [(lvl, text) for lvl, text in heading_stack if lvl < level]
            heading_stack.append((level, title))
            current_label = " > ".join(text for _, text in heading_stack)
            section_start = idx

    if section_start < len(lines):
        sections.append((section_start, len(lines) - 1, current_label))

    chunks: list[dict[str, Any]] = []
    for start_idx, end_idx, label in sections:
        block_lines = lines[start_idx : end_idx + 1]
        block_text = "\n".join(block_lines).strip()
        if not block_text:
            continue
        if len(block_text) <= max_chunk_chars:
            chunks.append({
                "line_start": start_idx + 1,
                "line_end": end_idx + 1,
                "symbol": label,
                "content": block_text,
            })
        else:
            chunks.extend(
                _line_chunks(
                    block_lines,
                    start_line_no=start_idx + 1,
                    max_chunk_chars=max_chunk_chars,
                    overlap_lines=overlap_lines,
                    symbol=label,
                )
            )
    return chunks


def _chunk_structural_code(
    lines: list[str],
    *,
    max_chunk_chars: int,
    overlap_lines: int,
) -> list[dict[str, Any]]:
    """Split JS/TS/Rust/Go/C-like files on declaration boundaries."""
    boundaries: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        match = _STRUCTURAL_BOUNDARY_RE.match(line)
        if match:
            symbol = next((g.strip() for g in match.groups() if g and g.strip()), "block")
            boundaries.append((idx, symbol))

    if not boundaries:
        return _line_chunks(
            lines,
            start_line_no=1,
            max_chunk_chars=max_chunk_chars,
            overlap_lines=overlap_lines,
            symbol="module",
        )

    spans: list[tuple[int, int, str]] = []
    if boundaries[0][0] > 0:
        spans.append((0, boundaries[0][0] - 1, "module"))
    for idx, (line_idx, sym) in enumerate(boundaries):
        end_idx = (boundaries[idx + 1][0] - 1) if idx + 1 < len(boundaries) else len(lines) - 1
        spans.append((line_idx, end_idx, sym))

    chunks: list[dict[str, Any]] = []
    for start_idx, end_idx, sym in spans:
        block_lines = lines[start_idx : end_idx + 1]
        block_text = "\n".join(block_lines).strip()
        if not block_text:
            continue
        if len(block_text) <= max_chunk_chars:
            chunks.append({
                "line_start": start_idx + 1,
                "line_end": end_idx + 1,
                "symbol": sym,
                "content": block_text,
            })
        else:
            chunks.extend(
                _line_chunks(
                    block_lines,
                    start_line_no=start_idx + 1,
                    max_chunk_chars=max_chunk_chars,
                    overlap_lines=overlap_lines,
                    symbol=sym,
                )
            )
    return chunks


def chunk_code_or_document(
    path: str,
    content: str,
    *,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    overlap_lines: int = DEFAULT_OVERLAP_LINES,
    contextual_headers: bool = True,
) -> list[dict[str, Any]]:
    """Produce structure-aware chunks with optional Contextual Retrieval headers."""
    normalized = (content or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.splitlines()
    if not lines:
        return []

    language = detect_language(path)
    raw_chunks: list[dict[str, Any]] | None = None

    if language == "python":
        raw_chunks = _chunk_python_ast(
            lines, normalized, max_chunk_chars=max_chunk_chars, overlap_lines=overlap_lines
        )
    elif language == "markdown":
        raw_chunks = _chunk_markdown(
            lines, max_chunk_chars=max_chunk_chars, overlap_lines=overlap_lines
        )
    elif language in {"javascript", "typescript", "rust", "go", "java", "kotlin", "swift", "ruby", "php"}:
        raw_chunks = _chunk_structural_code(
            lines, max_chunk_chars=max_chunk_chars, overlap_lines=overlap_lines
        )

    if not raw_chunks:
        raw_chunks = _line_chunks(
            lines,
            start_line_no=1,
            max_chunk_chars=max_chunk_chars,
            overlap_lines=overlap_lines,
            symbol=os.path.basename(path) or "document",
        )

    enriched: list[dict[str, Any]] = []
    for idx, chunk in enumerate(raw_chunks):
        raw_content = str(chunk.get("content") or "").strip()
        if not raw_content:
            continue
        line_start = int(chunk.get("line_start") or 1)
        line_end = int(chunk.get("line_end") or line_start)
        symbol = str(chunk.get("symbol") or "module")
        header = build_contextual_header(
            path=path,
            language=language,
            symbol=symbol,
            line_start=line_start,
            line_end=line_end,
        )
        contextual_content = f"{header}\n{raw_content}" if contextual_headers else raw_content
        enriched.append({
            "chunk_index": idx,
            "line_start": line_start,
            "line_end": line_end,
            "symbol": symbol,
            "language": language,
            "context_header": header,
            "content": raw_content,
            "contextual_content": contextual_content,
        })
    return enriched
