# SPDX-License-Identifier: GPL-2.0-only
"""Tests for rag_reranker: Cross-Encoder hook, MMR diversification, and Lost-in-the-Middle."""
from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import rag_reranker  # noqa: E402


class RagRerankerTests(unittest.TestCase):
    def test_mmr_eliminates_near_duplicates(self) -> None:
        candidates = [
            {"id": "a1", "content": "GPU junction temperature >= 95 disables forced offload num_gpu", "rerank_score": 0.95},
            {"id": "a2", "content": "GPU junction temperature >= 95 disables forced offload num_gpu copy", "rerank_score": 0.94},
            {"id": "b1", "content": "Atomic artifact publication uses SHA-256 and os.replace rollback", "rerank_score": 0.88},
        ]
        selected = rag_reranker.mmr_select(candidates, 2, lambda_mult=0.65)
        ids = [item["id"] for item in selected]
        self.assertEqual(ids, ["a1", "b1"])

    def test_mmr_with_dense_vectors(self) -> None:
        candidates = [
            {"id": "v1", "content": "first", "rerank_score": 1.0, "vector": [1.0, 0.0]},
            {"id": "v2", "content": "duplicate vec", "rerank_score": 0.99, "vector": [0.99, 0.01]},
            {"id": "v3", "content": "orthogonal vec", "rerank_score": 0.85, "vector": [0.0, 1.0]},
        ]
        selected = rag_reranker.mmr_select(candidates, 2, lambda_mult=0.6)
        self.assertEqual([s["id"] for s in selected], ["v1", "v3"])

    def test_lost_in_the_middle_ordering(self) -> None:
        ordered = rag_reranker.reorder_lost_in_the_middle([0, 1, 2, 3, 4, 5])
        self.assertEqual(ordered, [0, 2, 4, 5, 3, 1])
        self.assertEqual(rag_reranker.reorder_lost_in_the_middle([0, 1]), [0, 1])

    def test_cross_encoder_rejects_non_loopback_and_falls_back(self) -> None:
        with self.assertRaises(ValueError):
            rag_reranker.LocalCrossEncoderReranker(url="https://remote.example/v1/rerank")

        unreachable = rag_reranker.LocalCrossEncoderReranker(url="http://127.0.0.1:1/v1/rerank", timeout=0.2)
        items = [{"id": "x", "content": "alpha", "rerank_score": 0.5}]
        out, mode = unreachable.rerank("alpha", items)
        self.assertEqual(mode, "heuristic_fallback")
        self.assertEqual(out[0]["id"], "x")

    def test_partial_cross_encoder_scores_do_not_mix_bm25_and_model_scales(self) -> None:
        class _Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, _limit):
                return json.dumps({"results": [{"index": 0, "relevance_score": 0.1}]}).encode("utf-8")

        class _Opener:
            def open(self, _request, timeout):
                self.timeout = timeout
                return _Response()

        reranker = rag_reranker.LocalCrossEncoderReranker(url="http://127.0.0.1:8085/v1/rerank")
        reranker._opener = _Opener()
        candidates = [
            {"id": "scored", "content": "exact match", "score": 20.0},
            {"id": "unscored-b", "content": "candidate b", "score": 8.0},
            {"id": "unscored-c", "content": "candidate c", "score": 4.0},
        ]
        ranked, mode = reranker.rerank("query", candidates, score_key="score")
        self.assertEqual(mode, "cross_encoder")
        self.assertEqual([item["id"] for item in ranked], ["scored", "unscored-b", "unscored-c"])
        self.assertIsNone(ranked[1]["cross_encoder_score"])
        self.assertEqual(ranked[2]["pre_rerank_score"], 4.0)

    def test_cross_encoder_loopback_reranking_and_pipeline(self) -> None:
        class _FakeRerankHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                _ = self.rfile.read(length)
                body = json.dumps({
                    "results": [
                        {"index": 0, "relevance_score": 0.15},
                        {"index": 1, "relevance_score": 0.98},
                        {"index": 2, "relevance_score": 0.72},
                    ]
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), _FakeRerankHandler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            reranker = rag_reranker.LocalCrossEncoderReranker(url=f"http://127.0.0.1:{port}/v1/rerank")
            docs = [
                {"id": "d0", "content": "unrelated weather report", "rerank_score": 0.9},
                {"id": "d1", "content": "exact MCP JSON-RPC protocol implementation", "rerank_score": 0.3},
                {"id": "d2", "content": "OpenAI SSE streaming completions handler", "rerank_score": 0.4},
            ]
            ordered, meta = rag_reranker.rerank_pipeline(
                "MCP JSON-RPC", docs, limit=3, reranker=reranker
            )
            self.assertEqual(meta["reranker"], "cross_encoder")
            self.assertTrue(meta["mmr_applied"])
            self.assertTrue(meta["litm_applied"])
            # Top doc (d1) must be at index 0, second doc (d2) at the end edge (index -1)
            self.assertEqual(ordered[0]["id"], "d1")
            self.assertEqual(ordered[-1]["id"], "d2")
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
