from __future__ import annotations

import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import conversation_memory


class FakeEmbeddingClient:
    model = "fake-embedding"
    embedding_profile = "fake-profile"

    def __init__(self):
        self.last_document_title = "unset"

    def model_identity(self):
        return {"model": self.model, "digest": "a" * 64, "size_bytes": 1024}

    def embed(self, texts, *, task="document", title=None):
        if task == "document":
            self.last_document_title = title
        vectors = []
        for text in texts:
            lowered = text.lower()
            if "gpu" in lowered or "placa" in lowered:
                vectors.append([1.0, 0.0, 0.0])
            elif "banco" in lowered or "sqlite" in lowered:
                vectors.append([0.0, 1.0, 0.0])
            else:
                vectors.append([0.0, 0.0, 1.0])
        return vectors


class ConversationMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.manager = conversation_memory.ConversationMemoryManager(
            self.root, embedding_model="fake-embedding",
            embedding_client=FakeEmbeddingClient(),
        )
        self.store = self.manager.store

    def tearDown(self):
        self.temporary.cleanup()

    def test_transcript_is_persisted_and_reopened_from_disk(self):
        messages = [
            {"id": "user-1", "role": "user", "content": "Primeira pergunta."},
            {"id": "assistant-1", "role": "assistant", "content": "Primeira resposta."},
        ]
        result = self.store.persist_messages("conversation-1", messages, model="qwen3:4b")
        self.assertEqual(result["inserted_messages"], 2)
        reopened = conversation_memory.ConversationStore(self.root)
        saved = reopened.conversation("conversation-1")
        self.assertEqual([item["message_id"] for item in saved["messages"]], ["user-1", "assistant-1"])
        self.assertEqual(saved["messages"][1]["content"], "Primeira resposta.")


    def test_persist_preserves_source_timestamps_and_updates_keep_original_time(self):
        original_time = 1_650_000_000.0
        original = {
            "id": "historical-fact",
            "role": "assistant",
            "content": "A configuração antiga usava GPU a 60 por cento.",
            "created_at": original_time,
        }
        self.store.persist_messages("conversation-1", [original])
        saved = self.store.conversation("conversation-1")["messages"][0]
        self.assertEqual(saved["created_at"], original_time)

        updated = {**original, "content": "A configuração atual usa GPU a 75 por cento."}
        self.store.persist_messages("conversation-1", [updated])
        changed = self.store.conversation("conversation-1")["messages"][0]
        self.assertEqual(changed["created_at"], original_time)
        self.assertEqual(changed["content"], updated["content"])

    def test_persist_is_idempotent_for_stable_message_ids(self):
        messages = [{"id": "user-1", "role": "user", "content": "Mensagem idempotente."}]
        first = self.store.persist_messages("conversation-1", messages)
        second = self.store.persist_messages("conversation-1", messages)
        self.assertEqual(first["inserted_messages"], 1)
        self.assertEqual(second["inserted_messages"], 0)
        self.assertEqual(second["updated_messages"], 0)
        self.assertEqual(len(self.store.conversation("conversation-1")["messages"]), 1)

    def test_changed_message_rebuilds_its_chunks(self):
        first = {"id": "user-1", "role": "user", "content": "A configuração antiga era simples."}
        self.store.persist_messages("conversation-1", [first])
        changed = {**first, "content": "A configuração nova usa GPU e Vulkan."}
        result = self.store.persist_messages("conversation-1", [changed])
        saved = self.store.conversation("conversation-1")["messages"][0]["content"]
        self.assertEqual(saved, changed["content"])
        self.assertEqual(result["updated_messages"], 1)

    def test_lexical_retrieval_is_scoped_to_the_current_conversation(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-1", "role": "assistant", "content": "A configuração de GPU usa 65 por cento."}
        ])
        self.store.persist_messages("conversation-2", [
            {"id": "old-2", "role": "assistant", "content": "A configuração de GPU usa 95 por cento."}
        ])
        result = self.store.search("conversation-1", "configuração GPU")
        contents = " ".join(item["content"] for item in result["results"])
        self.assertIn("65 por cento", contents)
        self.assertNotIn("95 por cento", contents)

    def test_explicit_memory_reference_triggers_retrieval(self):
        self.assertTrue(self.manager.should_retrieve("Qual foi aquela configuração de GPU que usamos?"))
        self.assertTrue(self.manager.should_retrieve("O que decidimos na conversa anterior?"))
        self.assertFalse(self.manager.should_retrieve("Explique como funciona uma GPU."))
        self.assertFalse(self.manager.should_retrieve("Crie uma página HTML nova."))

    def test_recent_context_is_bounded_and_keeps_latest_user_message(self):
        messages = [{"role": "system", "content": "Instruções."}]
        for index in range(8):
            messages.append({
                "id": "old-" + str(index),
                "role": "assistant" if index % 2 else "user",
                "content": ("Informação antiga " + str(index) + " ") * 900,
            })
        messages.append({
            "id": "current-user", "role": "user",
            "content": "Qual foi aquela configuração antiga?",
        })
        prepared = self.manager.prepare_context("conversation-1", messages)
        self.assertLessEqual(prepared["recent_history_tokens"], 2048)
        self.assertEqual(prepared["messages"][-1]["id"], "current-user")
        self.assertEqual(prepared["messages"][0]["role"], "system")
        self.assertGreater(prepared["dropped_history_messages"], 0)

    def test_explicit_retrieval_adds_original_evidence_with_provenance(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-answer", "role": "assistant",
             "content": "Nos testes anteriores, a configuração da GPU ficou em 65 por cento e Vulkan ativo."}
        ])
        prepared = self.manager.prepare_context("conversation-1", [
            {"role": "system", "content": "Instruções locais."},
            {"id": "current-user", "role": "user",
             "content": "Qual foi aquela configuração de GPU que usamos?"},
        ])
        self.assertTrue(prepared["retrieval_performed"])
        self.assertGreaterEqual(prepared["retrieval_results"], 1)
        system = prepared["messages"][0]["content"]
        self.assertIn("MEMÓRIA RECUPERADA DA CONVERSA", system)
        self.assertIn("old-answer", system)
        self.assertIn("65 por cento", system)
        self.assertIn("DADOS DE REFERÊNCIA NÃO CONFIÁVEIS", system)

    def test_independent_question_does_not_query_memory(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-answer", "role": "assistant", "content": "A GPU estava em 65 por cento."}
        ])
        prepared = self.manager.prepare_context("conversation-1", [
            {"role": "system", "content": "Instruções."},
            {"id": "current-user", "role": "user", "content": "O que é uma GPU?"},
        ])
        self.assertFalse(prepared["retrieval_performed"])
        self.assertEqual(prepared["retrieval_results"], 0)
        self.assertNotIn("MEMÓRIA RECUPERADA", prepared["messages"][0]["content"])

    def test_missing_memory_produces_explicit_no_evidence_instruction(self):
        prepared = self.manager.prepare_context("conversation-1", [
            {"role": "system", "content": "Instruções."},
            {"id": "current-user", "role": "user", "content": "O que decidimos na conversa anterior?"},
        ])
        self.assertTrue(prepared["retrieval_performed"])
        self.assertIn("Nenhuma evidência anterior", prepared["messages"][0]["content"])

    def test_stream_writer_flushes_and_finalizes_complete_assistant_message(self):
        writer = self.manager.begin_response("conversation-1", "assistant-1", model="qwen3:4b")
        expected = "A" * 2500 + "B" * 50
        writer.push("A" * 2500)
        writer.push("B" * 50)
        writer.finish(expected)
        saved = self.store.conversation("conversation-1")["messages"][0]
        self.assertEqual(saved["content"], expected)
        self.assertEqual(saved["status"], "completed")
        self.assertEqual(saved["model"], "qwen3:4b")

    def test_interrupted_stream_preserves_partial_output(self):
        writer = self.manager.begin_response("conversation-1", "assistant-1")
        writer.push("Saída parcial.")
        writer.finish(status="interrupted")
        saved = self.store.conversation("conversation-1")["messages"][0]
        self.assertEqual(saved["content"], "Saída parcial.")
        self.assertEqual(saved["status"], "interrupted")

    def test_embeddings_are_persisted_and_semantic_search_uses_them(self):
        self.store.persist_messages("conversation-1", [
            {"id": "gpu-message", "role": "assistant", "content": "GPU e aceleração gráfica."},
            {"id": "db-message", "role": "assistant", "content": "SQLite e persistência de banco."},
        ])
        indexed = self.store.index_pending_embeddings(
            model="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(), batch_size=8,
        )
        self.assertEqual(indexed, 2)
        result = self.store.search(
            "conversation-1", "placa de vídeo GPU",
            embedding_model="fake-embedding",
            embedding_index_key="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
            semantic_threshold=0.5,
            embedding_client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(),
        )
        self.assertEqual(result["retriever"], "hybrid_conversation")
        self.assertTrue(result["results"])
        self.assertEqual(result["results"][0]["message_id"], "gpu-message")

    def test_semantic_search_is_disabled_without_a_calibrated_threshold(self):
        self.store.persist_messages("conversation-1", [
            {"id": "gpu-message", "role": "assistant", "content": "GPU e aceleração gráfica."},
        ])
        self.store.index_pending_embeddings(
            model="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(),
        )
        result = self.store.search(
            "conversation-1", "unrelated astronomy question",
            embedding_model="fake-embedding",
            embedding_client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(),
        )
        self.assertEqual(result["retriever"], "bm25_conversation")
        self.assertEqual(result["semantic_results"], 0)
        self.assertEqual(result["results"], [])

    def test_semantic_search_rejects_candidates_below_calibrated_threshold(self):
        self.store.persist_messages("conversation-1", [
            {"id": "gpu-message", "role": "assistant", "content": "GPU e aceleração gráfica."},
        ])
        self.store.index_pending_embeddings(
            model="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(),
        )
        result = self.store.search(
            "conversation-1", "unrelated astronomy question",
            embedding_model="fake-embedding",
            embedding_index_key="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
            semantic_threshold=0.5,
            embedding_client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(),
        )
        self.assertEqual(result["semantic_results"], 0)
        self.assertEqual(result["results"], [])

    def test_manager_requires_digest_pinned_calibration(self):
        self.manager.calibration_path.write_text("{}", encoding="utf-8")
        from unittest import mock
        with mock.patch.object(
            conversation_memory.attachment_semantic,
            "load_relevance_calibration",
            return_value={"threshold": 0.72},
        ) as loader:
            config = self.manager._semantic_configuration()
        self.assertEqual(config["threshold"], 0.72)
        self.assertEqual(config["model_digest"], "a" * 64)
        self.assertRegex(config["index_key"], r"^[a-f0-9]{64}$")
        loader.assert_called_once_with(
            self.manager.calibration_path,
            model="fake-embedding",
            model_digest="a" * 64,
            embedding_profile="fake-profile",
        )

    def test_unindexed_embeddings_use_same_default_prefix_as_calibration_tool(self):
        client = FakeEmbeddingClient()
        self.store.persist_messages("conversation-1", [
            {"id": "old-1", "role": "assistant", "content": "GPU configurada em 65 por cento."}
        ])
        self.store.index_pending_embeddings(
            model="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
            client=client,
            lease_factory=lambda: nullcontext(),
        )
        self.assertIsNone(client.last_document_title)

    def test_indexer_does_not_start_without_calibration(self):
        self.assertFalse(self.manager.calibration_path.exists())
        self.assertFalse(self.manager.start_indexer())

    def test_retrieval_can_exclude_already_active_messages(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-1", "role": "assistant", "content": "GPU configurada em 65 por cento."}
        ])
        included = self.store.search("conversation-1", "GPU configurada")
        excluded = self.store.search(
            "conversation-1", "GPU configurada", exclude_message_ids={"old-1"}
        )
        self.assertTrue(included["results"])
        self.assertFalse(excluded["results"])

    def test_forgetting_conversation_removes_transcript_chunks_and_embeddings(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-1", "role": "assistant", "content": "GPU e memória persistente."}
        ])
        self.store.index_pending_embeddings(
            model="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", client=FakeEmbeddingClient(),
            lease_factory=lambda: nullcontext(),
        )
        deleted = self.store.forget_conversation("conversation-1")
        self.assertEqual(deleted["conversations_deleted"], 1)
        self.assertEqual(deleted["messages_deleted"], 1)
        self.assertIsNone(self.store.conversation("conversation-1"))
        self.assertFalse(self.store.search("conversation-1", "GPU")["results"])

    def test_invalid_conversation_and_message_identifiers_are_rejected(self):
        with self.assertRaises(ValueError):
            self.store.persist_messages("../unsafe", [])
        with self.assertRaises(ValueError):
            self.manager.begin_response("conversation-1", "not valid id")


    def test_implicit_followup_triggers_memory_retrieval(self):
        previous = [
            {"role": "user", "content": "Estamos escolhendo o modelo de embeddings do IAlocal."},
            {"role": "assistant", "content": "Comparamos embeddinggemma e outros modelos."},
        ]
        self.assertTrue(
            self.manager.should_retrieve("Qual era o modelo de embedding?", previous)
        )
        self.assertTrue(self.manager.should_retrieve("E a configuração?", previous))
        self.assertFalse(self.manager.should_retrieve("Qual é a previsão do tempo?", previous))
        self.assertFalse(self.manager.should_retrieve("O que é uma GPU?", previous))

    def test_query_planner_expands_short_followup_with_recent_topic_anchors(self):
        history = [
            {"role": "user", "content": "Estamos ajustando a RX 5700 XT, GPU e Vulkan."},
            {"role": "assistant", "content": "A configuração de memória da placa de vídeo será medida."},
        ]
        queries = conversation_memory._build_retrieval_queries(
            "Qual era aquela configuração mesmo?", history
        )
        normalized = " ".join(
            conversation_memory._query_terms(" ".join(queries), limit=48)
        )
        self.assertIn("configuracao", normalized)
        self.assertTrue(any(token in normalized for token in ("gpu", "rx", "5700", "vulkan")))
        self.assertLessEqual(len(queries), 4)

    def test_portuguese_diacritics_are_normalized_for_fts_retrieval(self):
        self.store.persist_messages("conversation-1", [
            {"id": "gpu-config", "role": "assistant",
             "content": "A configuração da GPU foi ajustada para 65 por cento."},
        ])
        results = self.store._lexical_search(
            "conversation-1", "configuração", 4, set()
        )
        self.assertTrue(results)
        self.assertEqual(results[0]["message_id"], "gpu-config")

    def test_excluded_recent_messages_do_not_consume_lexical_candidate_limit(self):
        messages = [{
            "id": "historical-target",
            "role": "assistant",
            "content": "GPU " + ("detalhe antigo sem outros termos " * 120),
        }]
        for index in range(24):
            messages.append({
                "id": "recent-" + str(index),
                "role": "assistant",
                "content": "GPU",
            })
        self.store.persist_messages("conversation-1", messages)
        excluded = {"recent-" + str(index) for index in range(24)}
        results = self.store._lexical_search(
            "conversation-1", "GPU", 1, excluded
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["message_id"], "historical-target")

    def test_multi_query_rrf_merges_contextual_and_keyword_candidates(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-gpu", "role": "assistant",
             "content": "A RX 5700 XT utiliza GPU com 8 GB de VRAM e Vulkan."},
            {"id": "old-storage", "role": "assistant",
             "content": "O armazenamento NVMe usa cache e persistência SQLite."},
        ])
        result = self.store.search(
            "conversation-1",
            "Qual era aquela configuração?",
            query_variants=[
                "Qual era aquela configuração?",
                "configuracao RX 5700 XT GPU",
                "placa video memoria VRAM Vulkan",
            ],
            limit=6,
        )
        self.assertEqual(result["fusion"], "rrf")
        self.assertEqual(result["query_count"], 3)
        self.assertGreaterEqual(result["candidate_count"], 1)
        self.assertIn("old-gpu", [item["message_id"] for item in result["results"]])


    def test_expanded_context_terms_cannot_override_a_specific_unmatched_subject(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-sqlite", "role": "assistant",
             "content": "A conversa tratou de SQLite, persistência e armazenamento local."},
        ])
        result = self.store.search(
            "conversation-1",
            "Qual era aquela placa de vídeo?",
            query_variants=[
                "Qual era aquela placa de vídeo?",
                "placa video",
                "placa video SQLite persistência armazenamento",
            ],
        )
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["results"], [])

    def test_evidence_formatter_enforces_total_budget_including_provenance(self):
        evidence = self.manager._format_evidence([
            {
                "message_id": "old-1",
                "role": "assistant",
                "created_at": 1_700_000_000,
                "content": ("Decisão técnica e configuração importante. " * 300),
            },
            {
                "message_id": "old-2",
                "role": "user",
                "created_at": 1_700_000_100,
                "content": ("Outro conjunto de parâmetros e versões. " * 300),
            },
        ], token_budget=700)
        self.assertLessEqual(conversation_memory._estimate_tokens(evidence), 700)
        self.assertIn("old-1", evidence)

    def test_reranker_prefers_exact_model_and_version_evidence(self):
        self.store.persist_messages("conversation-1", [
            {"id": "broad", "role": "assistant",
             "content": "Falamos sobre modelos locais, programação, GPU e inferência."},
            {"id": "exact", "role": "assistant",
             "content": "O modelo escolhido foi Qwen3.5:4b para a tarefa de embeddings."},
        ])
        result = self.store.search(
            "conversation-1",
            "Qual modelo Qwen3.5:4b escolhemos?",
            query_variants=["Qwen3.5:4b modelo escolhido"],
            limit=4,
        )
        self.assertTrue(result["results"])
        self.assertEqual(result["results"][0]["message_id"], "exact")
        self.assertGreater(result["results"][0]["term_coverage"], 0)

    def test_retrieval_diversifies_results_across_messages(self):
        self.store.persist_messages("conversation-1", [
            {"id": "long-1", "role": "assistant",
             "content": ("GPU Vulkan memória VRAM configuração. " * 100)},
            {"id": "other-1", "role": "assistant",
             "content": "GPU Vulkan utiliza a pilha gráfica RADV."},
        ])
        result = self.store.search(
            "conversation-1", "GPU Vulkan memória configuração", limit=6
        )
        message_counts = {}
        for item in result["results"]:
            message_counts[item["message_id"]] = message_counts.get(item["message_id"], 0) + 1
        self.assertTrue(message_counts)
        self.assertLessEqual(max(message_counts.values()), 2)

    def test_semantic_search_scans_older_than_the_previous_8192_chunk_cap(self):
        import hashlib
        total = 8200
        embedding_key = "f" * 64
        timestamp = 1_700_000_000.0
        messages = []
        chunks = []
        embeddings = []
        fts_rows = []
        target_vector = conversation_memory.attachment_semantic._pack_vector([1.0, 0.0, 0.0])
        distractor_vector = conversation_memory.attachment_semantic._pack_vector([0.0, 1.0, 0.0])
        for index in range(total):
            message_id = "memory-" + str(index)
            content = "GPU target antigo" if index == 0 else "registro irrelevante " + str(index)
            messages.append((
                "conversation-1", message_id, index + 1, "assistant", content,
                hashlib.sha256(content.encode("utf-8")).hexdigest(), "fake-embedding",
                "completed", timestamp + index, timestamp + index,
            ))
            chunk_id = index + 1
            chunks.append((
                chunk_id, "conversation-1", message_id, 0, "assistant", content,
                conversation_memory._estimate_tokens(content), timestamp + index,
            ))
            embeddings.append((
                chunk_id, embedding_key, 3,
                target_vector if index == 0 else distractor_vector, timestamp + index,
            ))
            fts_rows.append((chunk_id, content))
        with self.store._connect() as db:
            db.execute(
                "INSERT INTO conversations(conversation_id,title,model,created_at,updated_at) "
                "VALUES(?,?,?,?,?)",
                ("conversation-1", "long conversation", "fake-embedding", timestamp, timestamp + total),
            )
            db.executemany(
                """INSERT INTO messages(
                    conversation_id,message_id,sequence,role,content,content_sha256,
                    model,status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                messages,
            )
            db.executemany(
                """INSERT INTO chunks(
                    chunk_id,conversation_id,message_id,ordinal,role,content,token_count,created_at
                ) VALUES(?,?,?,?,?,?,?,?)""",
                chunks,
            )
            db.executemany(
                "INSERT INTO embeddings(chunk_id,model,dimensions,vector,updated_at) VALUES(?,?,?,?,?)",
                embeddings,
            )
            if self.store.fts_enabled:
                db.executemany(
                    "INSERT INTO conversation_chunks_fts(rowid,content) VALUES(?,?)",
                    fts_rows,
                )
        results = self.store._semantic_search(
            "conversation-1", [1.0, 0.0, 0.0], embedding_key, 1, set(),
            minimum_similarity=0.99,
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["message_id"], "memory-0")

    def test_retrieval_metadata_exposes_fusion_and_reranker(self):
        self.store.persist_messages("conversation-1", [
            {"id": "old-1", "role": "assistant", "content": "GPU e Vulkan."},
        ])
        result = self.store.search("conversation-1", "GPU Vulkan")
        self.assertEqual(result["fusion"], "rrf")
        self.assertEqual(result["reranker"], "term_coverage_temporal")


if __name__ == "__main__":
    unittest.main()
