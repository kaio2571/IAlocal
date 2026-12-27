import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import http_router
import model_studio


def jsonl(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False) + "\n"


def chatml_record(user: str = "Oi", answer: str = "Olá") -> dict:
    return {
        "messages": [
            {"role": "user", "content": user},
            {"role": "assistant", "content": answer},
        ]
    }


class FakeHandler:
    def __init__(self, payload: dict | None = None) -> None:
        raw = json.dumps(payload or {}).encode("utf-8")
        self.rfile = io.BytesIO(raw)
        self.headers = {
            "Host": "127.0.0.1:47653",
            "Content-Type": "application/json",
            "Content-Length": str(len(raw)),
        }
        self.status = None
        self.body = None

    def _host_allowed(self) -> bool:
        return True

    def _origin_allowed(self) -> bool:
        return True

    def _json(self, status: int, payload: dict, cors: bool = True) -> None:
        self.status = status
        self.body = payload


class DatasetNormalizationTests(unittest.TestCase):
    def test_normalizes_chatml_and_calculates_hash(self):
        result = model_studio.normalize_jsonl(jsonl(chatml_record()))
        self.assertEqual(result["format"], "chatml")
        self.assertEqual(result["example_count"], 1)
        self.assertEqual(len(result["sha256"]), 64)
        stored = json.loads(result["canonical_jsonl"].decode("utf-8"))
        self.assertEqual(stored["messages"][0]["role"], "user")

    def test_normalizes_alpaca_to_chat_messages(self):
        record = {"instruction": "Explique", "input": "RAG", "output": "Busca aumentada."}
        result = model_studio.normalize_jsonl(jsonl(record), "alpaca")
        stored = json.loads(result["canonical_jsonl"].decode("utf-8"))
        self.assertEqual(stored["messages"][0]["content"], "Explique\n\nInput:\nRAG")
        self.assertEqual(stored["messages"][1]["role"], "assistant")

    def test_alpaca_system_prompt_is_preserved(self):
        result = model_studio.normalize_jsonl(
            jsonl({"system": "Seja conciso", "instruction": "Explique", "output": "RAG"}),
            "alpaca",
        )
        stored = json.loads(result["canonical_jsonl"].decode("utf-8"))
        self.assertEqual(stored["messages"][0], {"role": "system", "content": "Seja conciso"})

    def test_normalizes_sharegpt_aliases(self):
        record = {
            "conversations": [
                {"from": "human", "value": "Como funciona?"},
                {"from": "gpt", "value": "Por etapas."},
            ]
        }
        result = model_studio.normalize_jsonl(jsonl(record), "sharegpt")
        self.assertEqual(result["format"], "sharegpt")
        self.assertEqual(result["example_count"], 1)

    def test_auto_accepts_mixed_formats_and_reports_them(self):
        content = jsonl(chatml_record()) + jsonl(
            {"instruction": "Oi", "input": "", "output": "Olá"}
        )
        result = model_studio.normalize_jsonl(content)
        self.assertEqual(result["format"], "mixed")
        self.assertEqual(result["detected_formats"], ["alpaca", "chatml"])

    def test_explicit_format_rejects_mismatched_record(self):
        with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_format_mismatch"):
            model_studio.normalize_jsonl(
                jsonl({"instruction": "Oi", "output": "Olá"}), "chatml"
            )

    def test_duplicate_examples_are_removed_and_reported(self):
        record = jsonl(chatml_record())
        result = model_studio.normalize_jsonl(record + record)
        self.assertEqual(result["example_count"], 1)
        self.assertEqual(result["duplicate_count"], 1)
        self.assertTrue(any(item.startswith("duplicate_examples_removed") for item in result["warnings"]))

    def test_blank_lines_are_ignored_and_reported(self):
        result = model_studio.normalize_jsonl("\n" + jsonl(chatml_record()) + "\n")
        self.assertEqual(result["empty_line_count"], 2)
        self.assertTrue(any(item.startswith("empty_lines_ignored") for item in result["warnings"]))

    def test_rejects_unknown_or_unhashable_format_value(self):
        for value in ("unknown", [], None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_format_unsupported"):
                    model_studio.normalize_jsonl(jsonl(chatml_record()), value)

    def test_rejects_multimodal_content_and_untrusted_roles(self):
        with self.assertRaisesRegex(model_studio.ModelStudioError, "chatml_content_must_be_text"):
            model_studio.normalize_jsonl(jsonl({
                "messages": [
                    {"role": "user", "content": [{"type": "image"}]},
                    {"role": "assistant", "content": "Não aceito payload multimodal."},
                ]
            }))
        with self.assertRaisesRegex(model_studio.ModelStudioError, "chatml_role_unsupported"):
            model_studio.normalize_jsonl(jsonl({
                "messages": [
                    {"role": "tool", "content": "output"},
                    {"role": "assistant", "content": "resposta"},
                ]
            }))

    def test_rejects_dataset_level_fields_without_an_explicit_schema(self):
        chatml_with_tools = jsonl({
            "messages": [
                {"role": "user", "content": "run"},
                {"role": "assistant", "content": "cannot execute"},
            ],
            "tools": [{"name": "shell"}],
        })
        with self.assertRaisesRegex(model_studio.ModelStudioError, "chatml_record_fields_unsupported"):
            model_studio.normalize_jsonl(chatml_with_tools)
        sharegpt_with_metadata = jsonl({
            "conversations": [
                {"from": "human", "value": "question"},
                {"from": "gpt", "value": "answer"},
            ],
            "weights": [0.0, 1.0],
        })
        with self.assertRaisesRegex(model_studio.ModelStudioError, "sharegpt_record_fields_unsupported"):
            model_studio.normalize_jsonl(sharegpt_with_metadata)

    def test_rejects_duplicate_json_keys_and_silent_semantic_fields(self):
        duplicate_key_line = '{"messages":[{"role":"user","content":"a","content":"b"},{"role":"assistant","content":"c"}]}\n'
        with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_invalid_json_line"):
            model_studio.normalize_jsonl(duplicate_key_line)
        chatml_with_tool_metadata = jsonl({
            "messages": [
                {"role": "assistant", "content": "call", "tool_calls": [{"name": "x"}]},
                {"role": "user", "content": "continue"},
            ]
        })
        with self.assertRaisesRegex(model_studio.ModelStudioError, "chatml_message_fields_unsupported"):
            model_studio.normalize_jsonl(chatml_with_tool_metadata)
        sharegpt_with_weight = jsonl({
            "conversations": [
                {"from": "human", "value": "question"},
                {"from": "gpt", "value": "answer", "loss": False},
            ]
        })
        with self.assertRaisesRegex(model_studio.ModelStudioError, "sharegpt_message_fields_unsupported"):
            model_studio.normalize_jsonl(sharegpt_with_weight)
        ambiguous_sharegpt = jsonl({
            "conversations": [
                {"from": "human", "role": "user", "value": "question"},
                {"from": "gpt", "value": "answer"},
            ]
        })
        with self.assertRaisesRegex(model_studio.ModelStudioError, "sharegpt_message_fields_ambiguous"):
            model_studio.normalize_jsonl(ambiguous_sharegpt)

    def test_rejects_unpaired_unicode_surrogates(self):
        malformed_unicode = jsonl({
            "messages": [
                {"role": "user", "content": "pergunta"},
                {"role": "assistant", "content": "\ud800"},
            ]
        })
        with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_content_invalid_unicode"):
            model_studio.normalize_jsonl(malformed_unicode)

    def test_rejects_invalid_json_and_empty_dataset(self):
        with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_invalid_json_line"):
            model_studio.normalize_jsonl("{not json}\n")
        with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_has_no_valid_examples"):
            model_studio.normalize_jsonl("\n \n")

    def test_accepts_utf8_bom_without_counting_it_as_example_content(self):
        result = model_studio.normalize_jsonl("\ufeff" + jsonl(chatml_record()))
        self.assertEqual(result["example_count"], 1)

    def test_rejects_dataset_size_over_limit(self):
        content = " " * (model_studio.MAX_DATASET_BYTES + 1)
        with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_size_invalid"):
            model_studio.normalize_jsonl(content)


class DatasetStoreTests(unittest.TestCase):
    def test_store_is_private_and_listing_does_not_return_dataset_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = model_studio.DatasetStore(Path(temporary) / "state")
            created = store.create(
                name="Conjunto inicial",
                data_format="chatml",
                content=jsonl(chatml_record()),
                source="manual test",
                license_name="CC-BY-4.0",
            )
            rows = store.list()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["dataset_id"], created["dataset_id"])
            self.assertNotIn("canonical_jsonl", rows[0])
            self.assertNotIn("content", rows[0])
            self.assertEqual(stat.S_IMODE(store.root.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(store.db_path.stat().st_mode), 0o600)

    def test_internal_content_read_verifies_registered_sha256(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = model_studio.DatasetStore(Path(temporary) / "state")
            created = store.create(name="read test", data_format="auto", content=jsonl(chatml_record()))
            content = store.read_content(created["dataset_id"])
            self.assertEqual(content, model_studio.normalize_jsonl(jsonl(chatml_record()))["canonical_jsonl"])
            with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_id_invalid"):
                store.read_content("../outside")

    def test_dataset_can_be_removed_from_registry(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = model_studio.DatasetStore(Path(temporary) / "state")
            created = store.create(name="remover", data_format="auto", content=jsonl(chatml_record()))
            removed = store.delete(created["dataset_id"])
            self.assertTrue(removed["deleted"])
            self.assertEqual(store.list(), [])
            with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_not_found"):
                store.read_content(created["dataset_id"])

    def test_same_dataset_content_cannot_be_registered_twice(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = model_studio.DatasetStore(Path(temporary) / "state")
            content = jsonl(chatml_record())
            store.create(name="um", data_format="auto", content=content)
            with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_already_registered"):
                store.create(name="dois", data_format="auto", content=content)

    def test_storage_quota_is_enforced_transactionally(self):
        with tempfile.TemporaryDirectory() as temporary:
            normalized = model_studio.normalize_jsonl(jsonl(chatml_record()))
            store = model_studio.DatasetStore(
                Path(temporary) / "state",
                max_storage_bytes=normalized["size_bytes"] - 1,
            )
            with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_storage_quota_exceeded"):
                store.create(name="limite", data_format="auto", content=jsonl(chatml_record()))
            self.assertEqual(store.list(), [])

    def test_symlink_database_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "state"
            root = state / "model-studio"
            root.mkdir(parents=True)
            target = Path(temporary) / "outside.sqlite3"
            target.write_text("not a database", encoding="utf-8")
            (root / "datasets.sqlite3").symlink_to(target)
            with self.assertRaisesRegex(model_studio.ModelStudioError, "dataset_database_symlink_rejected"):
                model_studio.DatasetStore(state)


class CompatibilityTests(unittest.TestCase):
    def test_rdna1_linux_keeps_unsloth_and_qlora_unvalidated(self):
        probe = {
            "platform": "Linux",
            "gpu_targets": ["gfx1010"],
            "package_versions": {"bitsandbytes": "0.49.0", "unsloth": "2026.12"},
        }
        result = model_studio._backend_readiness(probe)
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["backends"]["qlora_bitsandbytes"]["state"], "not_validated_for_detected_target")
        self.assertEqual(result["backends"]["unsloth"]["state"], "not_validated_for_detected_target")

    def test_presence_of_packages_does_not_enable_training(self):
        result = model_studio._backend_readiness({
            "platform": "Linux",
            "gpu_targets": ["gfx1100"],
            "package_versions": {"torch": "2.9.1", "peft": "0.18.0", "trl": "0.25.0"},
        })
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["training_state"], "not_enabled")
        self.assertEqual(result["backends"]["transformers_peft_trl"]["state"], "not_integrated")

    def test_registered_api_is_bounded_and_declares_three_routes(self):
        registry = http_router.RouteRegistry()
        model_studio.register_routes(registry, SimpleNamespace())
        found = {(route.method, route.path): route for route in registry.routes()}
        self.assertIn(("GET", "/v1/engine/model-studio/status"), found)
        self.assertIn(("GET", "/v1/engine/model-studio/datasets"), found)
        self.assertIn(("POST", "/v1/engine/model-studio/datasets"), found)
        self.assertIn(("POST", "/v1/engine/model-studio/datasets/delete"), found)
        self.assertEqual(found[("POST", "/v1/engine/model-studio/datasets")].auth, "bearer_or_loopback")
        self.assertEqual(
            found[("POST", "/v1/engine/model-studio/datasets")].request_schema["additionalProperties"],
            False,
        )

    def test_dataset_delete_route_removes_registered_dataset(self):
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(
            os.environ, {"IALOCAL_AI_ROOT": temporary}, clear=False
        ), mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            store = model_studio.DatasetStore(
                Path(temporary) / "Agents" / "ialocal-agent" / "state"
            )
            created = store.create(
                name="API delete",
                data_format="auto",
                content=jsonl(chatml_record()),
            )
            registry = http_router.RouteRegistry()
            model_studio.register_routes(registry, SimpleNamespace())
            handler = FakeHandler({"dataset_id": created["dataset_id"]})
            self.assertTrue(registry.dispatch(
                "POST", "/v1/engine/model-studio/datasets/delete", handler
            ))
            self.assertEqual(handler.status, 200)
            self.assertTrue(handler.body["dataset"]["deleted"])
            self.assertEqual(store.list(), [])

    def test_dataset_post_rejects_unrecognized_payload_fields(self):
        registry = http_router.RouteRegistry()
        model_studio.register_routes(registry, SimpleNamespace())
        handler = FakeHandler({
            "content": jsonl(chatml_record()),
            "path": "/tmp/unsafe.jsonl",
        })
        with mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            self.assertTrue(registry.dispatch(
                "POST", "/v1/engine/model-studio/datasets", handler
            ))
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.body["error"], "dataset_payload_has_unknown_fields")

    def test_dataset_post_uses_existing_loopback_auth_and_private_store(self):
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(
            os.environ, {"IALOCAL_AI_ROOT": temporary}, clear=False
        ), mock.patch.dict(os.environ, {"IALOCAL_API_KEY": ""}):
            registry = http_router.RouteRegistry()
            model_studio.register_routes(registry, SimpleNamespace())
            handler = FakeHandler({
                "name": "API local",
                "format": "chatml",
                "content": jsonl(chatml_record()),
            })
            self.assertTrue(registry.dispatch(
                "POST", "/v1/engine/model-studio/datasets", handler
            ))
            self.assertEqual(handler.status, 201)
            self.assertEqual(handler.body["dataset"]["example_count"], 1)
            self.assertTrue(
                (Path(temporary) / "Agents" / "ialocal-agent" / "state" /
                 "model-studio" / "datasets.sqlite3").is_file()
            )


if __name__ == "__main__":
    unittest.main()
