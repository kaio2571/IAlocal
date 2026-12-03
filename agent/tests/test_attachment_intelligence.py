import base64
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import attachment_store
import attachment_intelligence


class AttachmentIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "state" / "attachments"
        self.store = attachment_store.AttachmentStore(self.root)
        self.index = attachment_intelligence.AttachmentIntelligenceIndex(self.store)
        self.conversation_id = "conversation-intelligence-001"

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, content: bytes, filename: str = "large.md"):
        return self.store.ingest_base64(
            conversation_id=self.conversation_id,
            filename=filename,
            content_base64=base64.b64encode(content).decode("ascii"),
        )

    def test_index_covers_source_with_contiguous_hash_verified_byte_ranges(self):
        content = (("alpha beta gamma delta\n" * 1700) + "UniqueNeedleAtEnd\n").encode("utf-8")
        manifest = self.ingest(content)
        indexed = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(indexed["status"], "ready")
        self.assertEqual(indexed["indexed_bytes"], len(content))
        self.assertGreater(indexed["chunk_count"], 1)

        index_path = self.root / manifest["attachment_id"] / "intelligence.sqlite3"
        with sqlite3.connect(index_path) as db:
            rows = list(db.execute(
                "SELECT start_byte,end_byte,sha256,bloom FROM chunks ORDER BY chunk_id"
            ))
        cursor = 0
        reconstructed = hashlib.sha256()
        with self.store.open_source_stream(
            attachment_id=manifest["attachment_id"], conversation_id=self.conversation_id
        )[1] as stream:
            for start, end, expected_hash, bloom in rows:
                self.assertEqual(start, cursor)
                self.assertGreater(end, start)
                self.assertEqual(len(bloom), attachment_intelligence.BLOOM_BYTES)
                stream.seek(start)
                part = stream.read(end - start)
                self.assertEqual(hashlib.sha256(part).hexdigest(), expected_hash)
                reconstructed.update(part)
                cursor = end
        self.assertEqual(cursor, len(content))
        self.assertEqual(reconstructed.hexdigest(), manifest["sha256"])

    def test_utf8_codepoint_split_at_chunk_boundary_is_reassembled(self):
        content = (b"a" * (attachment_intelligence.DEFAULT_CHUNK_BYTES - 1)
                   + "€".encode("utf-8")
                   + b" boundary-token "
                   + ("tail text\n" * 4000).encode("utf-8"))
        manifest = self.ingest(content)
        indexed = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(indexed["status"], "ready")
        self.assertEqual(indexed["indexed_bytes"], len(content))
        result = self.index.search(
            manifest["attachment_id"], conversation_id=self.conversation_id,
            query="boundary token", limit=3,
        )
        self.assertTrue(result["segments"])
        self.assertTrue(any("boundary-token" in item["content"] for item in result["segments"]))

    def test_casefold_expansion_keeps_exact_unicode_source_locator(self):
        content = ("before text ßeta marker and a useful nearby excerpt\n" * 900).encode("utf-8")
        manifest = self.ingest(content)
        result = self.index.search(
            manifest["attachment_id"], conversation_id=self.conversation_id,
            query="sseta marker", limit=3,
        )
        matching = next(item for item in result["segments"] if "ßeta marker" in item["content"])
        locator = matching["locator"]
        raw = self.store.read_source(
            attachment_id=manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(raw[locator["start_byte"]:locator["end_byte"]].decode("utf-8"), matching["content"])

    def test_lexical_retrieval_returns_exact_source_locator_and_snippet_hash(self):
        content = (
            ("ordinary paragraph about local files and processing.\n" * 1000)
            + "The secret watermark is WTR-7391 and belongs to the archived report.\n"
            + ("closing neutral text.\n" * 200)
        ).encode("utf-8")
        manifest = self.ingest(content)
        result = self.index.search(
            manifest["attachment_id"],
            conversation_id=self.conversation_id,
            query="Where is the watermark WTR-7391?",
            limit=5,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["retrieval_method"], "lexical_bloom_exact_rerank")
        self.assertTrue(result["segments"])
        best = result["segments"][0]
        self.assertIn("WTR-7391", best["content"])
        locator = best["locator"]
        self.assertEqual(
            hashlib.sha256(best["content"].encode("utf-8")).hexdigest(),
            locator["snippet_sha256"],
        )
        self.assertLess(locator["start_byte"], locator["end_byte"])
        source = self.store.read_source(
            attachment_id=manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(
            source[locator["start_byte"]:locator["end_byte"]].decode("utf-8"),
            best["content"],
        )

    def test_empty_or_unmatched_queries_return_explicit_preview_not_full_coverage(self):
        content = ("alpha beta gamma\n" * 900).encode("utf-8")
        manifest = self.ingest(content)
        result = self.index.search(
            manifest["attachment_id"], conversation_id=self.conversation_id,
            query="veryraretermnotpresent", limit=3,
        )
        self.assertEqual(result["coverage"], "selected_segments")
        self.assertEqual(result["retrieval_fallback"], "no_lexical_match")
        self.assertTrue(result["segments"])
        self.assertTrue(result["segments"][0]["content"])

    def test_index_build_resumes_from_durable_checkpoint_after_interruption(self):
        content = (("repeated words and document tokens\n" * 20) * 1500).encode("utf-8")
        manifest = self.ingest(content)
        calls = []

        def interrupt_after_first_checkpoint(event):
            calls.append(event)
            if event["status"] == "indexing":
                raise RuntimeError("simulated_agent_stop")

        with self.assertRaisesRegex(RuntimeError, "simulated_agent_stop"):
            self.index.ensure_index(
                manifest["attachment_id"], conversation_id=self.conversation_id,
                on_progress=interrupt_after_first_checkpoint,
            )
        self.assertTrue(calls)
        index_path = self.root / manifest["attachment_id"] / "intelligence.sqlite3"
        with sqlite3.connect(index_path) as db:
            state = dict(db.execute("SELECT key,value FROM metadata"))
        self.assertEqual(state["status"], "building")
        self.assertGreater(int(state["indexed_bytes"]), 0)
        self.assertLess(int(state["indexed_bytes"]), len(content))

        resumed = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(resumed["status"], "ready")
        self.assertEqual(resumed["indexed_bytes"], len(content))

    def test_ready_index_is_reused_without_rewriting(self):
        content = ("stable text for repeated index access\n" * 1200).encode("utf-8")
        manifest = self.ingest(content)
        first = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        index_path = self.root / manifest["attachment_id"] / "intelligence.sqlite3"
        first_mtime = index_path.stat().st_mtime_ns
        second = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(first["chunk_count"], second["chunk_count"])
        self.assertEqual(index_path.stat().st_mtime_ns, first_mtime)

    def test_ready_index_with_non_contiguous_offsets_is_rebuilt(self):
        content = ("source remains authoritative across index recovery\n" * 1400).encode("utf-8")
        manifest = self.ingest(content)
        first = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertGreater(first["chunk_count"], 1)
        index_path = self.root / manifest["attachment_id"] / "intelligence.sqlite3"
        with sqlite3.connect(index_path) as db:
            db.execute("UPDATE chunks SET start_byte = start_byte + 1 WHERE chunk_id = 1")
            db.commit()

        rebuilt = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation_id
        )
        self.assertEqual(rebuilt["status"], "ready")
        self.assertEqual(rebuilt["indexed_bytes"], len(content))
        with sqlite3.connect(index_path) as db:
            rows = list(db.execute(
                "SELECT chunk_id,start_byte,end_byte FROM chunks ORDER BY chunk_id"
            ))
        cursor = 0
        for expected_id, (chunk_id, start, end) in enumerate(rows):
            self.assertEqual(chunk_id, expected_id)
            self.assertEqual(start, cursor)
            self.assertGreater(end, start)
            cursor = end
        self.assertEqual(cursor, len(content))

    def test_source_mutation_after_ingest_fails_integrity_gate(self):
        original = ("original immutable content\n" * 1000).encode("utf-8")
        manifest = self.ingest(original)
        source_path = self.root / manifest["attachment_id"] / "source.bin"
        source_path.write_bytes(("tampered immutable content\n" * 1000).encode("utf-8"))
        with self.assertRaises(attachment_intelligence.IntelligenceIndexError) as error:
            self.index.ensure_index(
                manifest["attachment_id"], conversation_id=self.conversation_id
            )
        self.assertEqual(error.exception.code, "attachment_integrity_mismatch")

    def test_index_and_search_are_conversation_scoped(self):
        manifest = self.ingest(b"private content with unique token")
        with self.assertRaises(attachment_intelligence.IntelligenceIndexError) as error:
            self.index.ensure_index(
                manifest["attachment_id"], conversation_id="another-conversation"
            )
        self.assertEqual(error.exception.code, "attachment_not_found")


if __name__ == "__main__":
    unittest.main()
