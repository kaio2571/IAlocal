import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import universal_model_catalog as catalog


class CatalogConnectionLifecycleTests(unittest.TestCase):
    def test_database_initialization_runs_once_per_path(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog.UniversalModelCatalog(temp)
            with mock.patch.object(catalog.UniversalModelCatalog, "_initialize") as initialize:
                catalog.UniversalModelCatalog(temp)
                initialize.assert_not_called()

    def test_connection_context_closes_sqlite_handle(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            connection = db.connect()
            with connection:
                connection.execute("SELECT 1")
            with self.assertRaisesRegex(catalog.sqlite3.ProgrammingError, "closed"):
                connection.execute("SELECT 1")


class RedirectSecurityTests(unittest.TestCase):
    def test_legacy_civitai_selection_falls_back_to_official_huggingface_only(self):
        self.assertEqual(catalog._select_official_sources(["huggingface", "civitai"]), ["huggingface"])
        with self.assertRaisesRegex(ValueError, "invalid_catalog_sources"):
            catalog._select_official_sources(["civitai"])
        with self.assertRaisesRegex(ValueError, "invalid_catalog_sources"):
            catalog._select_official_sources(["huggingface", "unknown"])

    def test_api_urls_reject_nonstandard_ports_credentials_and_wrong_paths(self):
        invalid_urls = [
            "https://huggingface.co:8443/api/models",
            "https://user@huggingface.co/api/models",
            "https://huggingface.co/other/path",
            "http://huggingface.co/api/models",
            "https://civitai.com:444/api/v1/models",
            "https://civitai.com/api/v1/models#fragment",
        ]
        for url in invalid_urls:
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "catalog_source_url_rejected"):
                catalog._validated_api_url(url)

    def test_api_urls_accept_only_official_https_api_origins(self):
        self.assertEqual(catalog._validated_api_url(
            "https://huggingface.co/api/models?limit=100"
        ).hostname, "huggingface.co")
        self.assertEqual(catalog._validated_api_url(
            "https://civitai.com/api/v1/models?limit=100"
        ).hostname, "civitai.com")

    def test_default_opener_keeps_system_proxy_support(self):
        with mock.patch.object(catalog.urllib.request, "getproxies", return_value={
            "https": "http://proxy.example:8080"
        }):
            opener = catalog.urllib.request.build_opener(catalog._SafeRedirectHandler())
        proxy_handlers = [
            handler for handler in opener.handlers
            if isinstance(handler, catalog.urllib.request.ProxyHandler)
        ]
        self.assertEqual(len(proxy_handlers), 1)
        self.assertEqual(proxy_handlers[0].proxies["https"], "http://proxy.example:8080")

    def test_redirect_handler_rejects_cross_host_redirect(self):
        handler = catalog._SafeRedirectHandler()
        request = catalog.urllib.request.Request("https://huggingface.co/api/models")
        with self.assertRaisesRegex(ValueError, "catalog_redirect_rejected"):
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://127.0.0.1/admin"
            )

    def test_redirect_handler_allows_same_host_same_path_https_redirect(self):
        handler = catalog._SafeRedirectHandler()
        request = catalog.urllib.request.Request("https://huggingface.co/api/models")
        redirected = handler.redirect_request(
            request, None, 302, "Found", {}, "https://huggingface.co/api/models?cursor=next"
        )
        self.assertEqual(redirected.full_url, "https://huggingface.co/api/models?cursor=next")

KOKORO_OFFICIAL_VOICES = [
    "af_alloy", "af_aoede", "af_bella", "af_heart", "af_jessica", "af_kore",
    "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
    "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael",
    "am_onyx", "am_puck", "am_santa",
    "bf_alice", "bf_emma", "bf_isabella", "bf_lily",
    "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
    "ef_dora", "em_alex", "em_santa", "ff_siwis",
    "hf_alpha", "hf_beta", "hm_omega", "hm_psi",
    "if_sara", "im_nicola",
    "jf_alpha", "jf_gongitsune", "jf_nezumi", "jf_tebukuro", "jm_kumo",
    "pf_dora", "pm_alex", "pm_santa",
    "zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi",
    "zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang",
]


def kokoro_upstream_hub_payload():
    return {
        "id": "hexgrad/Kokoro-82M",
        "author": "hexgrad",
        "pipeline_tag": "text-to-speech",
        "tags": ["text-to-speech", "license:apache-2.0"],
        "cardData": {"license": "apache-2.0"},
        "config": {},
        "siblings": [
            {"rfilename": "kokoro-v1_0.pth"},
            *[{"rfilename": "voices/" + voice + ".pt"} for voice in KOKORO_OFFICIAL_VOICES],
        ],
        "downloads": 15_812_002,
        "likes": 6_358,
        "gated": False,
        "sha": "f3ff3571791e39611d31c381e3a41a3af07b4987",
    }


class CatalogRecordTests(unittest.TestCase):
    def test_huggingface_record_extracts_description_license_and_formats(self):
        record = catalog._hf_record({
            "id": "Qwen/Small-LLM",
            "author": "Qwen",
            "pipeline_tag": "text-generation",
            "tags": ["transformers", "safetensors"],
            "cardData": {"description": "A small language model.", "license": "apache-2.0"},
            "config": {"model_type": "llama", "num_parameters": 7000000000},
            "siblings": [{"rfilename": "model.safetensors"}, {"rfilename": "tokenizer.json"}],
            "downloads": 100,
            "likes": 5,
            "gated": False,
        })
        self.assertEqual(record["source_model_id"], "Qwen/Small-LLM")
        self.assertEqual(record["category"], "text-generation")
        self.assertEqual(record["description"], "A small language model.")
        self.assertEqual(record["license"], "apache-2.0")
        self.assertEqual(record["formats"], ["safetensors"])
        self.assertEqual(record["parameter_count"], "7000000000")

    def test_hardware_estimator_uses_parameter_count_and_marks_estimate(self):
        result = catalog._estimate_hardware_requirements({"parameter_count": "7000000000", "formats": ["GGUF"]})
        self.assertEqual(result["confidence"], "estimated")
        self.assertGreater(result["ram_min_gb"], 1)
        self.assertGreater(result["vram_min_gb"], 0)
        self.assertEqual(catalog._estimate_hardware_requirements({"parameter_count": None, "formats": []}), {})

    def test_huggingface_extracts_only_explicit_hardware_requirements(self):
        record = catalog._hf_record({"id": "Qwen/Hardware", "author": "Qwen",
            "cardData": {"ram_min_gb": 16, "vram_min_gb": 12, "gpu_vendor": "NVIDIA", "gpu_recommended_vram_gb": "24"}})
        self.assertEqual(record["hardware_requirements"], {"ram_min_gb": 16.0, "vram_min_gb": 12.0, "gpu_vendor": "NVIDIA"})

    def test_encoder_config_estimates_bge_small_bge_m3_and_bert_parameter_counts(self):
        bge_small = {
            "model_type": "bert", "architectures": ["BertModel"],
            "hidden_size": 384, "intermediate_size": 1536,
            "num_hidden_layers": 12, "num_attention_heads": 12,
            "vocab_size": 30522, "max_position_embeddings": 512,
            "type_vocab_size": 2, "torch_dtype": "float32",
        }
        bge_m3 = {
            "model_type": "xlm-roberta", "architectures": ["XLMRobertaModel"],
            "hidden_size": 1024, "intermediate_size": 4096,
            "num_hidden_layers": 24, "num_attention_heads": 16,
            "vocab_size": 250002, "max_position_embeddings": 8194,
            "type_vocab_size": 1, "torch_dtype": "float32",
        }
        bert_base = {
            "model_type": "bert", "architectures": ["BertForMaskedLM"],
            "hidden_size": 768, "intermediate_size": 3072,
            "num_hidden_layers": 12, "num_attention_heads": 12,
            "vocab_size": 30522, "max_position_embeddings": 512,
            "type_vocab_size": 2,
        }
        estimates = {
            "bge-small": catalog._encoder_config_parameter_count(bge_small),
            "bge-m3": catalog._encoder_config_parameter_count(bge_m3),
            "bert-base": catalog._encoder_config_parameter_count(bert_base),
        }
        self.assertAlmostEqual(estimates["bge-small"] / 1_000_000, 33.4, delta=1.0)
        self.assertAlmostEqual(estimates["bge-m3"] / 1_000_000, 568.0, delta=5.0)
        self.assertAlmostEqual(estimates["bert-base"] / 1_000_000, 110.0, delta=2.0)

    def test_decoder_config_estimates_llama_parameter_count(self):
        config = {
            "model_type": "llama", "architectures": ["LlamaForCausalLM"],
            "hidden_size": 4096, "intermediate_size": 14336,
            "num_hidden_layers": 32, "num_attention_heads": 32,
            "num_key_value_heads": 8, "vocab_size": 128256,
            "tie_word_embeddings": False,
        }
        count = catalog._decoder_config_parameter_count(config)
        self.assertIsNotNone(count)
        self.assertAlmostEqual(count / 1_000_000_000, 8.0, delta=0.35)
        self.assertIsNone(catalog._decoder_config_parameter_count({
            "model_type": "llama", "hidden_size": 4096, "num_attention_heads": 0,
        }))

    def test_decoder_config_estimate_is_used_when_hub_parameter_count_is_absent(self):
        record = catalog._hf_record({
            "id": "meta-llama/Llama-Test", "author": "meta-llama",
            "pipeline_tag": "text-generation",
            "config": {
                "model_type": "llama", "architectures": ["LlamaForCausalLM"],
                "hidden_size": 4096, "intermediate_size": 14336,
                "num_hidden_layers": 32, "num_attention_heads": 32,
                "num_key_value_heads": 8, "vocab_size": 128256,
                "tie_word_embeddings": False,
            },
            "siblings": [{"rfilename": "model.safetensors"}],
        })
        self.assertAlmostEqual(int(record["parameter_count"]) / 1_000_000_000, 8.0, delta=0.35)
        self.assertEqual(record["metadata"]["parameter_count_source"], "transformer_config_formula")

    def test_huggingface_record_uses_safetensors_parameter_metadata(self):
        record = catalog._hf_record({
            "id": "BAAI/bge-small-en-v1.5", "author": "BAAI",
            "pipeline_tag": "feature-extraction",
            "config": {
                "model_type": "bert", "architectures": ["BertModel"],
                "hidden_size": 384, "intermediate_size": 1536,
                "num_hidden_layers": 12, "num_attention_heads": 12,
                "vocab_size": 30522, "max_position_embeddings": 512,
                "type_vocab_size": 2, "torch_dtype": "float32",
            },
            "safetensors": {"parameters": {"F32": 33400000}},
            "siblings": [{"rfilename": "model.safetensors"}],
        })
        self.assertEqual(record["parameter_count"], "33400000")
        self.assertEqual(record["metadata"]["parameter_count_source"],
                         "huggingface_safetensors_parameter_count")
        self.assertEqual(record["metadata"]["parameter_dtype_counts"], {"F32": 33400000})
        self.assertTrue(record["metadata"]["cpu_fallback_estimated"])

    def test_huggingface_record_uses_encoder_config_when_parameter_count_is_absent(self):
        record = catalog._hf_record({
            "id": "BAAI/bge-m3", "author": "BAAI",
            "pipeline_tag": "feature-extraction",
            "config": {
                "model_type": "xlm-roberta", "architectures": ["XLMRobertaModel"],
                "hidden_size": 1024, "intermediate_size": 4096,
                "num_hidden_layers": 24, "num_attention_heads": 16,
                "vocab_size": 250002, "max_position_embeddings": 8194,
                "type_vocab_size": 1, "torch_dtype": "float32",
            },
            "siblings": [{"rfilename": "pytorch_model.bin"}],
        })
        self.assertAlmostEqual(int(record["parameter_count"]) / 1_000_000, 568.0, delta=5.0)
        self.assertEqual(record["metadata"]["parameter_count_source"], "transformer_config_formula")
        estimated = catalog._estimate_hardware_requirements(record)
        self.assertEqual(estimated["confidence"], "estimated")
        self.assertGreater(estimated["ram_min_gb"], 3.0)
        self.assertGreater(estimated["vram_min_gb"], 2.0)
        self.assertTrue(estimated["cpu_fallback"])

    def test_estimated_hardware_requirements_are_persisted_and_returned_to_store(self):
        record = catalog._hf_record({
            "id": "BAAI/bge-small-en-v1.5", "author": "BAAI",
            "pipeline_tag": "feature-extraction",
            "config": {
                "model_type": "bert", "architectures": ["BertModel"],
                "hidden_size": 384, "intermediate_size": 1536,
                "num_hidden_layers": 12, "num_attention_heads": 12,
                "vocab_size": 30522, "max_position_embeddings": 512,
                "type_vocab_size": 2, "torch_dtype": "float32",
            },
            "safetensors": {"parameters": {"F32": 33400000}},
            "siblings": [{"rfilename": "model.safetensors"}],
        })
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            with db.connect() as conn:
                self.assertEqual(db._upsert(conn, record), "inserted")
            result = db.list_models(query="bge-small-en-v1.5", limit=5)
        item = result["items"][0]
        self.assertGreater(item["ram_min_gb"], 0)
        self.assertGreater(item["vram_min_gb"], 0)
        self.assertEqual(item["requirement_confidence"], "estimated")
        self.assertTrue(item["requirements"]["cpu_fallback"])
        self.assertTrue(item["requirements"]["backend_unverified"])

    def test_huggingface_rejects_community_publishers(self):
        self.assertIsNone(catalog._hf_record({
            "id": "community-user/Unverified-Model", "author": "community-user",
            "pipeline_tag": "text-generation",
        }))

    def test_huggingface_official_publisher_has_brand_metadata(self):
        record = catalog._hf_record({
            "id": "meta-llama/Llama-Official", "author": "meta-llama",
            "pipeline_tag": "text-generation",
        })
        self.assertIsNotNone(record)
        self.assertTrue(record["metadata"]["official"])
        self.assertEqual(record["metadata"]["provider_brand"], "llama")

    def test_kokoro_is_allowed_only_as_an_exact_reviewed_upstream_repository(self):
        record = catalog._hf_record(kokoro_upstream_hub_payload())
        self.assertIsNotNone(record)
        self.assertEqual(record["source_model_id"], "hexgrad/Kokoro-82M")
        self.assertEqual(record["developer"], "hexgrad")
        self.assertEqual(record["provider_brand"] if "provider_brand" in record else record["metadata"]["provider_brand"], "kokoro")
        self.assertEqual(record["category"], "text-to-speech")
        self.assertEqual(record["modalities"], ["text", "audio"])
        self.assertEqual(record["parameter_count"], "82000000")
        self.assertEqual(record["metadata"]["parameter_count_source"], "verified_upstream_model_name")
        self.assertEqual(record["architecture"], "StyleTTS 2 + ISTFTNet")
        self.assertEqual(record["license"], "apache-2.0")
        self.assertIn("PyTorch", record["formats"])
        self.assertTrue(record["metadata"]["official"])
        self.assertTrue(record["metadata"]["cpu_fallback_estimated"])
        self.assertEqual(record["metadata"]["provider_brand"], "kokoro")
        self.assertEqual(record["metadata"]["voice_count"], 54)
        self.assertEqual(
            record["metadata"]["voice_languages"],
            ["en-GB", "en-US", "es", "fr-FR", "hi", "it", "pt-BR", "zh-CN", "ja"],
        )
        self.assertIn("54 pacotes oficiais de voz", record["description"])
        self.assertIn("GGUF e kokoro.cpp", record["description"])
        self.assertEqual(record["files"][0]["filename"], "kokoro-v1_0.pth")

    def test_kokoro_exact_repository_allowlist_does_not_trust_other_hexgrad_repositories(self):
        unrelated = kokoro_upstream_hub_payload()
        unrelated["id"] = "hexgrad/Unrelated-Model"
        self.assertIsNone(catalog._hf_record(unrelated))

        impersonated = kokoro_upstream_hub_payload()
        impersonated["author"] = "another-account"
        self.assertIsNone(catalog._hf_record(impersonated))

    def test_kokoro_upstream_record_is_searchable_with_voice_metadata_and_primary_pth_download(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            record = catalog._hf_record(kokoro_upstream_hub_payload())
            with db.connect() as conn:
                self.assertEqual(db._upsert(conn, record), "inserted")
            result = db.list_models(query="Kokoro-82M", category="text-to-speech", limit=5)
        self.assertEqual(result["total"], 1)
        item = result["items"][0]
        self.assertEqual(item["provider_brand"], "kokoro")
        self.assertEqual(item["voice_count"], 54)
        self.assertIn("pt-BR", item["voice_languages"])
        self.assertEqual(item["direct_download_filename"], "kokoro-v1_0.pth")
        self.assertTrue(item["requirements"]["cpu_fallback"])
        self.assertEqual(item["requirement_confidence"], "estimated")
        self.assertIn("kokoro.cpp", item["runtime_note"])

    def test_huggingface_rejects_author_namespace_mismatch(self):
        self.assertIsNone(catalog._hf_record({
            "id": "Qwen/Impersonated", "author": "unrelated-account",
            "pipeline_tag": "text-generation",
        }))

    def test_huggingface_next_link_accepts_only_official_api_path(self):
        valid = '<https://huggingface.co/api/models?cursor=opaque>; rel="next"'
        self.assertEqual(catalog._next_link(valid), "https://huggingface.co/api/models?cursor=opaque")
        with self.assertRaises(ValueError):
            catalog._next_link('<https://attacker.invalid/api/models?cursor=x>; rel="next"')

    def test_huggingface_unknown_task_is_not_misclassified_as_text(self):
        record = catalog._hf_record({"id": "Qwen/Unknown", "author": "Qwen", "pipeline_tag": "tabular-classification"})
        self.assertEqual(record["category"], "other")
        self.assertEqual(record["modalities"], ["unknown"])

    def test_civitai_extracts_versions_and_file_sizes(self):
        record = catalog._civitai_record({
            "id": 123,
            "name": "Example SDXL LoRA",
            "type": "LORA",
            "creator": {"username": "creator"},
            "description": "<p>Example <b>LoRA</b></p>",
            "modelVersions": [{
                "id": 456, "name": "v1", "baseModel": "SDXL 1.0",
                "files": [{"name": "weights.safetensors", "sizeKB": 2048,
                           "metadata": {"format": "SafeTensor"}, "downloadUrl": "https://example.invalid/file"}],
            }],
        })
        self.assertEqual(record["source_model_id"], "123")
        self.assertEqual(record["description"], "Example LoRA")
        self.assertEqual(record["variants"][0]["source_variant_id"], "456")
        self.assertEqual(record["files"][0]["size_bytes"], 2 * 1024 * 1024)

    def test_upsert_is_idempotent_and_creates_unknown_requirements(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            record = catalog._hf_record({
                "id": "Qwen/Idempotent", "author": "Qwen", "pipeline_tag": "text-generation",
                "cardData": {"description": "Test", "license": "mit"},
            })
            with db.connect() as conn:
                self.assertEqual(db._upsert(conn, record), "inserted")
            with db.connect() as conn:
                self.assertEqual(db._upsert(conn, record), "seen")
                count = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
                req = conn.execute("SELECT confidence,ram_min_gb,vram_min_gb FROM requirements").fetchone()
            self.assertEqual(count, 1)
            self.assertEqual(tuple(req), ("unknown", None, None))

    def test_huggingface_invalid_response_is_partial_not_successful_empty_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            with mock.patch.object(catalog, "_request_json", return_value={"unexpected": "shape"}):
                result = db.scan(["huggingface"])
            self.assertEqual(result["errors"], 1)
            source = next(x for x in db.status()["sources"] if x["source_id"] == "huggingface")
            self.assertFalse(source["scan_complete"])

    def test_civitai_is_not_scanned_without_official_publisher_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            with self.assertRaisesRegex(ValueError, "invalid_catalog_sources"):
                db.scan(["civitai"])

    def test_huggingface_scan_paginates_and_persists_checkpoint(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            pages = [
                [{"id": "Qwen/A", "author": "Qwen", "pipeline_tag": "text-generation"}],
                [{"id": "Qwen/B", "author": "Qwen", "pipeline_tag": "text-to-speech"}],
                [],
            ]
            requested = []
            def fake_request(url, return_headers=False):
                requested.append(url)
                payload = pages.pop(0)
                headers = {"Link": '<https://huggingface.co/api/models?cursor=next>; rel="next"'} if pages else {}
                return (payload, headers) if return_headers else payload
            with mock.patch.object(catalog, "PAGE_SIZE", 1), mock.patch.object(catalog, "_request_json", side_effect=fake_request):
                result = db.scan(["huggingface"])
            self.assertEqual(result["seen"], 2)
            self.assertEqual(result["inserted"], 2)
            self.assertEqual(result["errors"], 0)
            self.assertEqual(len(requested), 3)
            for url in requested:
                query = catalog.urllib.parse.parse_qs(catalog.urllib.parse.urlparse(url).query)
                self.assertEqual(query.get("fetch_config"), ["true"])
                self.assertEqual(query.get("full"), ["true"])
                self.assertEqual(query.get("cardData"), ["true"])
            status = db.status()
            self.assertEqual(status["models"], 2)
            self.assertTrue(next(x for x in status["sources"] if x["source_id"] == "huggingface")["scan_complete"])

    def test_civitai_files_with_same_name_remain_version_scoped(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            record = catalog._civitai_record({
                "id": 90, "name": "Multi Version Model", "type": "Checkpoint",
                "modelVersions": [
                    {"id": 901, "name": "v1", "files": [{"name": "model.safetensors", "sizeKB": 100,
                     "metadata": {"format": "SafeTensor"}, "downloadUrl": "https://example.invalid/v1"}]},
                    {"id": 902, "name": "v2", "files": [{"name": "model.safetensors", "sizeKB": 200,
                     "metadata": {"format": "SafeTensor"}, "downloadUrl": "https://example.invalid/v2"}]},
                ],
            })
            with db.connect() as conn:
                db._upsert(conn, record)
                files = conn.execute("SELECT source_variant_id,download_url FROM model_files ORDER BY source_variant_id").fetchall()
            self.assertEqual(len(files), 2)
            self.assertEqual([row["source_variant_id"] for row in files], ["901", "902"])

    def test_civitai_variant_records_source_backed_disk_requirement(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            record = catalog._civitai_record({
                "id": 88, "name": "Disk Estimate Model", "type": "Checkpoint",
                "modelVersions": [{
                    "id": 99, "name": "v1", "baseModel": "SD 1.5",
                    "files": [{"name": "model.safetensors", "sizeKB": 1048576,
                               "metadata": {"format": "SafeTensor"}, "downloadUrl": "https://example.invalid/model"}],
                }],
            })
            with db.connect() as conn:
                db._upsert(conn, record)
                requirement = conn.execute(
                    "SELECT disk_gb,confidence,ram_min_gb,vram_min_gb FROM requirements WHERE variant_pk IS NOT NULL"
                ).fetchone()
            self.assertEqual(requirement["disk_gb"], 1.0)
            self.assertEqual(requirement["confidence"], "source_metadata")
            self.assertIsNone(requirement["ram_min_gb"])
            self.assertIsNone(requirement["vram_min_gb"])

    def test_official_filter_migration_resets_mixed_catalog_cursor_once(self):
        with tempfile.TemporaryDirectory() as temp:
            first = catalog.UniversalModelCatalog(temp)
            with first.connect() as conn:
                conn.execute("DELETE FROM catalog_meta WHERE meta_key='official_filter_version'")
                conn.execute(
                    "UPDATE sources SET last_cursor=?,scan_complete=1 WHERE source_id='huggingface'",
                    ("https://huggingface.co/api/models?cursor=old-mixed-catalog",))
            # Simulate a new Agent process so this migration test bypasses the
            # per-process initialization cache.
            catalog.INITIALIZED_DATABASES.discard(str(first.db_path))
            second = catalog.UniversalModelCatalog(temp)
            with second.connect() as conn:
                source = conn.execute(
                    "SELECT last_cursor,scan_complete FROM sources WHERE source_id='huggingface'"
                ).fetchone()
                version = conn.execute(
                    "SELECT meta_value FROM catalog_meta WHERE meta_key='official_filter_version'"
                ).fetchone()
            self.assertIsNone(source["last_cursor"])
            self.assertEqual(source["scan_complete"], 0)
            self.assertEqual(version["meta_value"], "1")
            third = catalog.UniversalModelCatalog(temp)
            with third.connect() as conn:
                source = conn.execute(
                    "SELECT last_cursor,scan_complete FROM sources WHERE source_id='huggingface'"
                ).fetchone()
            self.assertIsNone(source["last_cursor"])
            self.assertEqual(source["scan_complete"], 0)

    def test_orphaned_running_job_is_marked_interrupted_after_restart(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(catalog.SCAN_STATE, {"running": False, "job_id": None}):
            db = catalog.UniversalModelCatalog(temp)
            job_id = "a" * 32
            with db.connect() as conn:
                conn.execute(
                    "INSERT INTO scan_jobs(job_id,started_at,status,sources_json,max_records) VALUES(?,?,'running','[]',0)",
                    (job_id, catalog.utcnow()))
            status = db.status()
            self.assertIsNone(status["active_job"])
            self.assertEqual(status["last_job"]["status"], "interrupted")
            self.assertEqual(status["last_job"]["error"], "process_restarted")

    def test_catalog_status_exposes_live_per_record_scan_progress(self):
        job_id = "b" * 32
        live_progress = {
            "records_seen": 37,
            "records_inserted": 30,
            "records_updated": 7,
            "errors": 0,
            "source_id": "huggingface",
        }
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(
            catalog.SCAN_STATE,
            {"running": True, "job_id": job_id, "progress": live_progress},
        ):
            db = catalog.UniversalModelCatalog(temp)
            with db.connect() as conn:
                conn.execute(
                    "INSERT INTO scan_jobs(job_id,started_at,status,sources_json,max_records) VALUES(?,?,'running','[]',100)",
                    (job_id, catalog.utcnow()),
                )
            status = db.status()
            self.assertEqual(status["active_job"]["job_id"], job_id)
            self.assertEqual(status["active_job"]["max_records"], 100)
            self.assertEqual(status["active_job"]["progress"]["records_seen"], 37)
            self.assertEqual(status["active_job"]["progress"]["records_inserted"], 30)
            self.assertEqual(status["active_job"]["progress"]["records_updated"], 7)

    def test_requirements_schema_includes_cpu_gpu_and_os_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            with db.connect() as conn:
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(requirements)")}
            self.assertTrue({"ram_min_gb", "cpu_min_cores", "gpu_vendor", "gpu_min_vram_gb",
                             "operating_systems_json", "disk_gb", "confidence"}.issubset(columns))

    def test_catalog_refresh_deletes_models_and_cascades_children(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            with db.connect() as conn:
                conn.execute("INSERT INTO models(source_id,source_model_id,name,first_seen_at,last_seen_at,content_hash) VALUES('huggingface','Qwen/test','test','now','now','hash')")
                model_pk = conn.execute("SELECT model_pk FROM models").fetchone()[0]
                conn.execute("INSERT INTO model_files(model_pk,filename) VALUES(?, 'weights.gguf')", (model_pk,))
                conn.execute("INSERT INTO requirements(model_pk,confidence,updated_at) VALUES(?, 'unknown', 'now')", (model_pk,))
            with mock.patch.object(db, "_scan_huggingface", return_value={"seen":0,"inserted":0,"updated":0,"errors":0}):
                db.scan(["huggingface"], 100)
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM models").fetchone()[0], 0)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM model_files").fetchone()[0], 0)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM requirements").fetchone()[0], 0)

    def test_scan_rejects_unknown_sources_and_invalid_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            with self.assertRaises(ValueError):
                db.scan(["unknown"])
            with self.assertRaises(ValueError):
                db.scan(["civitai"])
            with self.assertRaises(ValueError):
                db.scan(["huggingface"], -1)

    def test_scan_limit_is_total_across_sources_and_distributed(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            budgets = []
            def fake_hf(run_id, limit):
                budgets.append(("huggingface", limit))
                return {"seen": limit, "inserted": limit, "updated": 0, "errors": 0}
            with mock.patch.object(db, "_scan_huggingface", side_effect=fake_hf):
                result = db.scan(["huggingface"], 101)
            self.assertEqual(budgets, [("huggingface", 101)])
            self.assertEqual(result["seen"], 101)
            self.assertEqual(result["status"], "limited")

    def test_list_models_validates_pagination_and_filters(self):
        with tempfile.TemporaryDirectory() as temp:
            db = catalog.UniversalModelCatalog(temp)
            record = catalog._hf_record({"id": "Qwen/FilterMe", "author": "Qwen", "pipeline_tag": "text-generation"})
            with db.connect() as conn:
                db._upsert(conn, record)
            result = db.list_models(query="FilterMe", category="text-generation", limit=10)
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["items"][0]["name"], "FilterMe")
            self.assertTrue(result["items"][0]["official"])
            self.assertEqual(result["items"][0]["provider_brand"], "qwen")
            with self.assertRaises(ValueError):
                db.list_models(limit=0)


    def test_model_card_recommendations_extract_only_explicit_hardware_values(self):
        markdown = """
## Hardware requirements
Minimum RAM: 16 GB
Recommended VRAM: 24 GB
Minimum CPU: 8 cores
GPU: NVIDIA RTX 4090
"""
        result = catalog._extract_model_recommendations(markdown, "https://huggingface.co/Qwen/Test/raw/main/README.md")
        self.assertEqual(result["ram_min_gb"], 16)
        self.assertEqual(result["vram_recommended_gb"], 24)
        self.assertEqual(result["cpu_min_cores"], 8)
        self.assertIn("NVIDIA RTX 4090", result["gpu_vendor"])
        self.assertIn("evidence_url", result)

    def test_model_card_recommendations_ignore_unrelated_or_invalid_values(self):
        result = catalog._extract_model_recommendations("This model is fast and uses 999999 GB of imaginary RAM.", "https://example.invalid")
        self.assertEqual(result, {})

if __name__ == "__main__":
    unittest.main()
