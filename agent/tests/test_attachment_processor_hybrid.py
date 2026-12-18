import base64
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

    def embed(self, texts, *, task="document", title=None):
        vectors = []
        for text in texts:
            if "ref-8206" in text.casefold():
                vectors.append([1.0, 0.0])
            else:
                vectors.append([0.0, 1.0])
        return vectors


class AttachmentHybridRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = attachment_store.AttachmentStore(Path(self.temp.name) / "attachments")
        self.conversation_id = "conversation-hybrid-retrieval-001"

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
            context_window_tokens=4096,
        )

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

    def test_hybrid_fuses_semantic_and_lexical_routes_with_fake_embeddings(self):
        content = (
            ("ordinary maintenance and deployment notes.\n" * 500)
            + "The reference REF-8206 belongs to the final audit record.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        fake = FakeSemanticClient()
        settings = {
            "IALOCAL_SEMANTIC_RETRIEVAL": "1",
            "IALOCAL_EMBEDDING_MODEL": fake.model,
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
                    prepared_messages, info = self.prepare(manifest)
        source = info["sources"][0]
        self.assertEqual(source["retrieval_method"], "hybrid_rrf")
        self.assertEqual(source["semantic_model"], fake.model)
        self.assertTrue(source["segments"])

        # The Agent deliberately excludes attachment text from provenance metadata.
        # Verify the selected text in the actual model context, not in the metadata.
        context_text = "\\n".join(message["content"] for message in prepared_messages)
        self.assertIn("REF-8206", context_text)
        self.assertIn("lexical", source["segments"][0]["retrieval_routes"])
        self.assertIn("semantic", source["segments"][0]["retrieval_routes"])

    def test_semantic_failure_falls_back_to_lexical_without_aborting_chat(self):
        content = (
            ("ordinary maintenance and deployment notes.\n" * 500)
            + "The reference REF-8206 belongs to the final audit record.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        settings = {
            "IALOCAL_SEMANTIC_RETRIEVAL": "1",
            "IALOCAL_EMBEDDING_MODEL": "fake-embedding-v1",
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


if __name__ == "__main__":
    unittest.main()
