import base64
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import attachment_semantic
import attachment_store


class FakeEmbeddingClient:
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
            if "semanticneedle" in normalized or "find_the_unique_concept" in normalized:
                vectors.append([1.0, 0.0, 0.0])
            elif "anotherconcept" in normalized:
                vectors.append([0.0, 1.0, 0.0])
            else:
                vectors.append([0.0, 0.0, 1.0])
        return vectors


class AttachmentSemanticIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "attachments"
        self.store = attachment_store.AttachmentStore(self.root)
        self.conversation = "semantic-test-conversation"
        self.client = FakeEmbeddingClient()
        self.calibration_path = Path(self.temp.name) / "relevance-calibration.json"
        self.write_calibration(self.client)
        self.admission_patch = mock.patch.object(
            attachment_semantic.adaptive_memory_controller,
            "plan_embedding_admission",
            return_value={"status": "approved", "admitted": True, "reason": "test"},
        )
        self.admission_patch.start()
        self.addCleanup(self.admission_patch.stop)
        self.index = attachment_semantic.AttachmentSemanticIndex(
            self.store,
            model=self.client.model,
            client=self.client,
            batch_size=3,
            calibration_path=self.calibration_path,
        )

    def tearDown(self):
        self.temp.cleanup()

    def write_calibration(self, client, *, threshold=0.5):
        identity = client.model_identity()
        payload = {
            "schema_version": 2,
            "calibrations": [{
                "model": client.model,
                "model_digest": identity["digest"],
                "embedding_profile": client.embedding_profile,
                "method": "max_recall_at_target_precision",
                "threshold": threshold,
                "target_precision": 0.95,
                "measured_precision": 0.96,
                "measured_recall": 0.90,
                "sample_count": 40,
                "positive_count": 20,
                "negative_count": 20,
                "validation_precision": 0.96,
                "validation_precision_ci95_lower": 0.85,
                "validation_precision_ci95_upper": 0.99,
                "validation_recall": 0.88,
                "validation_sample_count": 40,
                "validation_positive_count": 20,
                "validation_negative_count": 20,
            }],
        }
        self.calibration_path.write_text(
            json.dumps(payload), encoding="utf-8"
        )

    def ingest(self, content: bytes):
        return self.store.ingest_base64(
            conversation_id=self.conversation,
            filename="semantic-report.txt",
            content_base64=base64.b64encode(content).decode("ascii"),
        )

    def test_loopback_client_rejects_remote_embedding_endpoint(self):
        with self.assertRaises(attachment_semantic.SemanticRetrievalError) as error:
            attachment_semantic.OllamaEmbeddingClient(
                "embeddinggemma", base_url="http://example.com:11434"
            )
        self.assertEqual(error.exception.code, "semantic_endpoint_must_be_loopback")

    def test_embeddinggemma_uses_asymmetric_retrieval_prefixes(self):
        client = attachment_semantic.OllamaEmbeddingClient("embeddinggemma:latest")
        self.assertEqual(
            client._format_inputs(["How is retrieval configured?"], task="query"),
            ["task: search result | query: How is retrieval configured?"],
        )
        self.assertEqual(
            client._format_inputs(
                ["def retrieve(): pass"], task="document", title="source.py"
            ),
            ["title: source.py | text: def retrieve(): pass"],
        )

    def test_embedding_profile_changes_when_prompt_profile_changes(self):
        first = attachment_semantic.OllamaEmbeddingClient(
            "embeddinggemma:latest",
            query_prefix="task: search result | query: ",
        )
        second = attachment_semantic.OllamaEmbeddingClient(
            "embeddinggemma:latest",
            query_prefix="task: code retrieval | query: ",
        )
        self.assertNotEqual(first.embedding_profile, second.embedding_profile)

    def test_non_embeddinggemma_model_defaults_to_no_task_prefix(self):
        client = attachment_semantic.OllamaEmbeddingClient("nomic-embed-text:latest")
        self.assertEqual(
            client._format_inputs(["query text"], task="query"),
            ["query text"],
        )
        self.assertEqual(
            client._format_inputs(["document text"], task="document"),
            ["document text"],
        )

    def test_indexes_and_reuses_digest_pinned_vectors(self):
        content = (
            ("ordinary text about installation and local resources.\n" * 800)
            + "The SEMANTICNEEDLE belongs to the last section.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        first = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation
        )
        semantic_db = self.root / manifest["attachment_id"] / "semantic.sqlite3"
        first_mtime = semantic_db.stat().st_mtime_ns
        second = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation
        )
        self.assertEqual(first["segment_count"], second["segment_count"])
        self.assertEqual(semantic_db.stat().st_mtime_ns, first_mtime)
        self.assertEqual(second["model"], self.client.model)
        self.assertEqual(second["model_digest"], self.client.model_identity()["digest"])
        self.assertTrue(second["memory_admission"]["admitted"])

    def test_semantic_search_returns_hash_verified_byte_locator(self):
        content = (
            ("background about deployments and ordinary maintenance.\n" * 300)
            + "A SEMANTICNEEDLE identifies the final audited control.\n"
        ).encode("utf-8")
        manifest = self.ingest(content)
        result = self.index.search(
            manifest["attachment_id"],
            conversation_id=self.conversation,
            query="find_the_unique_concept",
            limit=5,
        )
        self.assertEqual(result["retrieval_method"], "semantic_cosine")
        self.assertTrue(result["segments"])
        self.assertEqual(result["model_digest"], self.client.model_identity()["digest"])
        self.assertEqual(result["relevance_threshold"], 0.5)
        best = result["segments"][0]
        self.assertIn("SEMANTICNEEDLE", best["content"])
        locator = best["locator"]
        raw = self.store.read_source(
            attachment_id=manifest["attachment_id"], conversation_id=self.conversation
        )
        self.assertEqual(
            raw[locator["start_byte"]:locator["end_byte"]].decode("utf-8"),
            best["content"],
        )
        self.assertEqual(
            hashlib.sha256(best["content"].encode("utf-8")).hexdigest(),
            locator["snippet_sha256"],
        )

    def test_missing_calibration_fails_closed(self):
        content = (("ordinary deployment note.\n" * 300) + "SEMANTICNEEDLE\n").encode("utf-8")
        manifest = self.ingest(content)
        self.calibration_path.unlink()
        with self.assertRaises(attachment_semantic.SemanticRetrievalError) as error:
            self.index.search(
                manifest["attachment_id"],
                conversation_id=self.conversation,
                query="find_the_unique_concept",
            )
        self.assertEqual(error.exception.code, "semantic_threshold_not_calibrated")

    def test_below_threshold_results_are_rejected(self):
        content = (("ordinary deployment note.\n" * 300) + "ANOTHERCONCEPT\n").encode("utf-8")
        manifest = self.ingest(content)
        with self.assertRaises(attachment_semantic.SemanticRetrievalError) as error:
            self.index.search(
                manifest["attachment_id"],
                conversation_id=self.conversation,
                query="find_the_unique_concept",
            )
        self.assertEqual(error.exception.code, "semantic_no_relevant_results")

    def test_same_model_tag_with_new_digest_invalidates_index(self):
        content = (("some unique text about semantic indexing and testing.\n" * 300)).encode("utf-8")
        manifest = self.ingest(content)
        first = self.index.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation
        )
        second_client = FakeEmbeddingClient()
        second_client.model = self.client.model
        second_client.model_identity = lambda: {
            "model": second_client.model,
            "digest": "b" * 64,
            "size_bytes": 320 * 1024 * 1024,
        }
        second = attachment_semantic.AttachmentSemanticIndex(
            self.store,
            model=second_client.model,
            client=second_client,
            calibration_path=self.calibration_path,
        )
        rebuilt = second.ensure_index(
            manifest["attachment_id"], conversation_id=self.conversation
        )
        self.assertNotEqual(first["model_digest"], rebuilt["model_digest"])
        self.assertEqual(rebuilt["model_digest"], "b" * 64)

    def test_embedding_profile_change_requires_a_new_calibration(self):
        content = (("some unique text about semantic indexing and testing.\n" * 300)).encode("utf-8")
        manifest = self.ingest(content)
        alternate = FakeEmbeddingClient()
        alternate.embedding_profile = "b" * 64
        alternate_index = attachment_semantic.AttachmentSemanticIndex(
            self.store,
            model=alternate.model,
            client=alternate,
            calibration_path=self.calibration_path,
        )
        with self.assertRaises(attachment_semantic.SemanticRetrievalError) as error:
            alternate_index.search(
                manifest["attachment_id"],
                conversation_id=self.conversation,
                query="find_the_unique_concept",
            )
        self.assertEqual(error.exception.code, "semantic_threshold_not_calibrated")

    def test_invalid_keep_alive_is_rejected(self):
        with self.assertRaises(attachment_semantic.SemanticRetrievalError) as error:
            attachment_semantic.OllamaEmbeddingClient(
                "embeddinggemma", keep_alive="5h"
            )
        self.assertEqual(error.exception.code, "semantic_invalid_keep_alive")


if __name__ == "__main__":
    unittest.main()
