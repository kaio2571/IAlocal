# SPDX-License-Identifier: GPL-2.0-only
"""Tests for rag_chunking: Python AST, structural JS/Markdown, and Contextual Retrieval headers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import rag_chunking  # noqa: E402


class RagChunkingTests(unittest.TestCase):
    def test_python_ast_chunking_preserves_decorators_and_headers(self) -> None:
        code = (
            "import os\n\n"
            "@staticmethod\n"
            "def compute_score(x: int) -> int:\n"
            "    \"\"\"Docstring preserved.\"\"\"\n"
            "    return x * 2\n\n"
            "class ModelRouter:\n"
            "    def select(self, name: str) -> str:\n"
            "        return name\n"
        )
        chunks = rag_chunking.chunk_code_or_document("agent/router.py", code)
        symbols = [c["symbol"] for c in chunks]
        self.assertIn("def compute_score", symbols)
        self.assertIn("class ModelRouter", symbols)
        fn_chunk = next(c for c in chunks if c["symbol"] == "def compute_score")
        self.assertIn("@staticmethod", fn_chunk["content"])
        self.assertIn("[Contexto: agent/router.py | lang=python | symbol=def compute_score", fn_chunk["contextual_content"])

    def test_python_syntax_error_falls_back_safely(self) -> None:
        broken = "def broken(\n    x = 1\n"
        chunks = rag_chunking.chunk_code_or_document("agent/broken.py", broken)
        self.assertEqual(len(chunks), 1)
        self.assertIn("def broken(", chunks[0]["content"])

    def test_markdown_heading_hierarchy_preserved(self) -> None:
        md = "# Architecture\nIntro text.\n## RAG Pipeline\nDetails about BM25.\n### MMR Stage\nDeduplication.\n"
        chunks = rag_chunking.chunk_code_or_document("docs/arch.md", md)
        symbols = [c["symbol"] for c in chunks]
        self.assertIn("Architecture > RAG Pipeline > MMR Stage", symbols)

    def test_large_class_split_preserves_members_between_methods(self) -> None:
        large_body = "\\n".join(f"        value_{i} = {i}" for i in range(220))
        code = (
            "class LargeRuntime:\\n"
            "    def first(self):\\n"
            + large_body
            + "\\n    important_member = 'must_remain_indexed'\\n"
            + "    def second(self):\\n        return True\\n"
        )
        chunks = rag_chunking.chunk_code_or_document("agent/large_runtime.py", code, max_chunk_chars=2800)
        indexed = "\\n".join(item["content"] for item in chunks)
        self.assertIn("must_remain_indexed", indexed)
        self.assertIn("def first", indexed)
        self.assertIn("def second", indexed)

    def test_javascript_structural_chunking(self) -> None:
        js = (
            "export function initChat() {\n  return true;\n}\n\n"
            "export class StreamBuffer {\n  flush() { return []; }\n}\n"
        )
        chunks = rag_chunking.chunk_code_or_document("assets/chat.js", js)
        symbols = [c["symbol"] for c in chunks]
        self.assertIn("initChat", symbols)
        self.assertIn("StreamBuffer", symbols)


if __name__ == "__main__":
    unittest.main()
