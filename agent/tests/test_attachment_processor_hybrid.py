import base64
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import attachment_processor
import attachment_semantic
import attachment_store


class FakeSemanticClient:
    model = "fake-embedding-v1"
    embedding_profile = hashlib.sha256(b"fake-embedding-v1-profile").hexdigest()

    def model_identity(self):
        return {
            "model": self.model,
            "digest": hashlib.sha256(self.model.encode("utf-8")).hexdigest(),
            "size_bytes": 300 * 1024 * 1024,
        }

    def embed(self, texts, *, task="document", title=None):
        vectors = []
        for text in texts:
            normalized = text.casefold()
            if task == "query" or "ref-8206" in normalized or "semanticneedle" in normalized:
                vectors.append([1.0, 0.0])
            else:
                vectors.append([0.0, 1.0])
        return vectors


class AttachmentHybridRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = attachment_store.AttachmentStore(Path(self.temp.name) / "attachments")
        self.conversation_id = "conversation-hybrid-retrieval-001"
        self.calibration_path = Path(self.temp.name) / "relevance-calibration.json"

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, content: bytes):
        return self.store.ingest_base64(
            conversation_id=self.conversation_id,
            filename="hybrid-report.txt",
            content_base64=base64.b64encode(content).decode("ascii"),
        )

    def prepare(self, manifest):
        messages = [{
            "role": "user",
            "content": "Find the semantic reference REF-8206 in this report.",
        }]
        return attachment_processor.prepare_full_context(
            self.store,
            conversation_id=self.conversation_id,
            attachment_ids=[manifest["attachment_id"]],
            messages=messages,
            context_window_tokens=16384,
        )

    def write_calibration(self, fake):
        identity = fake.model_identity()
        self.calibration_path.write_text(json.dumps({
            "schema_version": 2,
            "calibrations": [{
                "model": fake.model,
                "model_digest": identity["digest"],
                "embedding_profile": fake.embedding_profile,
                "method": "max_recall_at_target_precision",
                "threshold": 0.5,
                "target_precision": 0.95,
                "measured_precision": 0.96,
                "validation_precision": 0.96,
                "validation_precision_ci95_lower": 0.85,
                "validation_precision_ci95_upper": 0.99,
                "validation_recall": 0.88,
                "validation_sample_count": 40,
                "validation_positive_count": 20,
                "validation_negative_count": 20,
                "measured_recall": 0.9,
                "sample_count": 40,
                "positive_count": 20,
                "negative_count": 20,
            }],
        }), encoding="utf-8")

    def test_hybrid_retrieval_is_opt_in_and_lexical_remains_default(self):
        content = (
            ("ordinary maintenance and deployment notes.\n" * 500)
            + "The reference REF-8206 belongs to the final audit record.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        with mock.patch.dict(os.environ, {"IALOCAL_SEMANTIC_RETRIEVAL": "0"}):
            with mock.patch.object(
                attachment_processor, "PRE_READ_CONTEXT_REJECTION_BYTES", 1024
            ):
                _messages, info = self.prepare(manifest)
        self.assertEqual(info["mode"], "deep_inspection")
        self.assertEqual(info["sources"][0]["retrieval_method"], "lexical_bloom_exact_rerank")

    def test_hybrid_fuses_rankings_but_preserves_semantic_window(self):
        content = (
            ("ordinary maintenance and deployment notes.\n" * 500)
            + "The reference REF-8206 belongs to the final audit record.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        fake = FakeSemanticClient()
        self.write_calibration(fake)
        settings = {
            "IALOCAL_SEMANTIC_RETRIEVAL": "1",
            "IALOCAL_EMBEDDING_MODEL": fake.model,
            "IALOCAL_EMBEDDING_CALIBRATION_FILE": str(self.calibration_path),
            "IALOCAL_EMBEDDING_KEEP_ALIVE": "15s",
        }
        with mock.patch.dict(os.environ, settings):
            with mock.patch.object(
                attachment_processor, "PRE_READ_CONTEXT_REJECTION_BYTES", 1024
            ):
                with mock.patch.object(
                    attachment_processor.attachment_semantic,
                    "OllamaEmbeddingClient",
                    return_value=fake,
                ):
                    with mock.patch.object(
                        attachment_processor.attachment_semantic.adaptive_memory_controller,
                        "plan_embedding_admission",
                        return_value={"status": "approved", "admitted": True},
                    ):
                        prepared_messages, info = self.prepare(manifest)
        source = info["sources"][0]
        self.assertEqual(source["retrieval_method"], "hybrid_rrf")
        self.assertEqual(source["semantic_model"], fake.model)
        self.assertEqual(source["semantic_model_digest"], fake.model_identity()["digest"])
        self.assertEqual(source["semantic_relevance_threshold"], 0.5)
        self.assertTrue(source["segments"])

        context_text = "\\n".join(message["content"] for message in prepared_messages)
        self.assertIn("REF-8206", context_text)
        selected = source["segments"][0]
        self.assertIn("lexical", selected["retrieval_routes"])
        self.assertIn("semantic", selected["retrieval_routes"])
        self.assertEqual(selected["retrieval_source"], "semantic")
        self.assertGreater(selected["content_chars"], 64)

    def test_semantic_failure_falls_back_to_lexical_without_aborting_chat(self):
        content = (
            ("ordinary maintenance and deployment notes.\n" * 500)
            + "The reference REF-8206 belongs to the final audit record.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        settings = {
            "IALOCAL_SEMANTIC_RETRIEVAL": "1",
            "IALOCAL_EMBEDDING_MODEL": "fake-embedding-v1",
            "IALOCAL_EMBEDDING_CALIBRATION_FILE": str(self.calibration_path),
        }
        with mock.patch.dict(os.environ, settings):
            with mock.patch.object(
                attachment_processor, "PRE_READ_CONTEXT_REJECTION_BYTES", 1024
            ):
                with mock.patch.object(
                    attachment_processor.attachment_semantic,
                    "OllamaEmbeddingClient",
                    side_effect=attachment_semantic.SemanticRetrievalError(
                        "semantic_service_unavailable"
                    ),
                ):
                    _messages, info = self.prepare(manifest)
        source = info["sources"][0]
        self.assertEqual(source["retrieval_method"], "lexical_bloom_exact_rerank")
        self.assertEqual(
            source["retrieval_fallback"],
            "semantic_unavailable:semantic_service_unavailable",
        )
        self.assertTrue(source["segments"])

    def test_unranked_lexical_previews_are_not_fused_as_candidates(self):
        fake = FakeSemanticClient()
        self.write_calibration(fake)
        content = (
            ("unrelated notes without matching terms.\n" * 900)
            + "A SEMANTICNEEDLE identifies relevant material.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        settings = {
            "IALOCAL_SEMANTIC_RETRIEVAL": "1",
            "IALOCAL_EMBEDDING_MODEL": fake.model,
            "IALOCAL_EMBEDDING_CALIBRATION_FILE": str(self.calibration_path),
        }
        with mock.patch.dict(os.environ, settings):
            with mock.patch.object(
                attachment_processor, "PRE_READ_CONTEXT_REJECTION_BYTES", 1024
            ):
                with mock.patch.object(
                    attachment_processor.attachment_semantic,
                    "OllamaEmbeddingClient",
                    return_value=fake,
                ):
                    with mock.patch.object(
                        attachment_processor.attachment_semantic.adaptive_memory_controller,
                        "plan_embedding_admission",
                        return_value={"status": "approved", "admitted": True},
                    ):
                        _messages, info = self.prepare(manifest)
        self.assertEqual(info["mode"], "deep_inspection")
        source = info["sources"][0]
        self.assertEqual(source["retrieval_method"], "hybrid_rrf")
        self.assertEqual(source["segments"][0]["retrieval_routes"], ["semantic"])


if __name__ == "__main__":
    unittest.main()
