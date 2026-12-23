import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adaptive_memory_controller as amcs


class AdaptiveMemoryControllerTests(unittest.TestCase):
    def test_memory_snapshot_reads_available_total_and_swap_in_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            meminfo = Path(temporary) / "meminfo"
            meminfo.write_text(
                "MemTotal:       16384000 kB\n"
                "MemAvailable:    8192000 kB\n"
                "SwapTotal:       4194304 kB\n"
                "SwapFree:        3145728 kB\n",
                encoding="ascii",
            )
            result = amcs.read_memory_snapshot(meminfo)
        self.assertEqual(result["total_bytes"], 16384000 * 1024)
        self.assertEqual(result["available_bytes"], 8192000 * 1024)
        self.assertEqual(result["swap_total_bytes"], 4194304 * 1024)
        self.assertEqual(result["swap_available_bytes"], 3145728 * 1024)

    def test_cgroup_v2_snapshot_reads_current_high_max_events_and_pressure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "cgroup"
            group = root / "user.slice" / "ialocal"
            group.mkdir(parents=True)
            (group / "memory.current").write_text("1073741824\n", encoding="ascii")
            (group / "memory.high").write_text("2147483648\n", encoding="ascii")
            (group / "memory.max").write_text("3221225472\n", encoding="ascii")
            (group / "memory.events").write_text("low 0\nhigh 2\nmax 1\noom 0\n", encoding="ascii")
            (group / "memory.pressure").write_text(
                "some avg10=0.12 avg60=0.08 avg300=0.03 total=9000\n"
                "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n",
                encoding="ascii",
            )
            proc = Path(temporary) / "proc-cgroup"
            proc.write_text("0::/user.slice/ialocal\n", encoding="ascii")
            result = amcs.read_cgroup_snapshot(proc, root)
        self.assertTrue(result["available"])
        self.assertEqual(result["current_bytes"], 1073741824)
        self.assertEqual(result["high_bytes"], 2147483648)
        self.assertEqual(result["max_bytes"], 3221225472)
        self.assertEqual(result["events"]["high"], 2)
        self.assertEqual(result["events"]["max"], 1)
        self.assertAlmostEqual(result["pressure"]["avg10"], 0.12)

    def test_cgroup_max_unlimited_is_not_treated_as_zero(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "cgroup"
            group = root / "test"
            group.mkdir(parents=True)
            (group / "memory.current").write_text("123\n", encoding="ascii")
            (group / "memory.high").write_text("max\n", encoding="ascii")
            (group / "memory.max").write_text("max\n", encoding="ascii")
            proc = Path(temporary) / "proc-cgroup"
            proc.write_text("0::/test\n", encoding="ascii")
            result = amcs.read_cgroup_snapshot(proc, root)
        self.assertTrue(result["available"])
        self.assertEqual(result["current_bytes"], 123)
        self.assertIsNone(result["high_bytes"])
        self.assertIsNone(result["max_bytes"])

    def test_kv_budget_uses_40_percent_and_respects_host_and_runtime_limits(self):
        gib = 1024 ** 3
        result = amcs.calculate_kv_budget(
            memory_available_bytes=8 * gib,
            reserve_bytes=1 * gib,
            non_kv_working_set_bytes=1 * gib,
            runtime_memory_max_bytes=4 * gib,
            runtime_memory_current_bytes=1 * gib,
        )
        self.assertEqual(result["target_bytes"], int(8 * gib * 0.40))
        self.assertEqual(result["host_headroom_bytes"], 6 * gib)
        self.assertEqual(result["safe_budget_bytes"], 2 * gib)
        self.assertLessEqual(result["safe_budget_bytes"], result["target_bytes"])

    def test_cgroup_current_and_limit_constrain_the_safe_kv_budget(self):
        gib = 1024 ** 3
        result = amcs.calculate_kv_budget(
            memory_available_bytes=16 * gib,
            reserve_bytes=1 * gib,
            cgroup_memory_max_bytes=4 * gib,
            cgroup_memory_current_bytes=3 * gib,
        )
        self.assertEqual(result["safe_budget_bytes"], 1 * gib)

    def test_kv_estimator_accounts_for_f16_and_q8_precision(self):
        metadata = {
            "block_count": 32,
            "attention_head_count_kv": 8,
            "attention_head_count": 32,
            "embedding_length": 4096,
        }
        f16 = amcs.estimate_kv_bytes_per_token(metadata, cache_precision="f16", overhead_ratio=1.0)
        q8 = amcs.estimate_kv_bytes_per_token(metadata, cache_precision="q8", overhead_ratio=1.0)
        self.assertEqual(f16["bytes_per_token"], 2 * 32 * 8 * 128 * 2)
        self.assertEqual(q8["bytes_per_token"], 2 * 32 * 8 * 128 * 1.0625)
        self.assertGreater(f16["bytes_per_token"], q8["bytes_per_token"])

    def test_qwen35_hybrid_kv_estimator_counts_only_full_attention_layers(self):
        profile = {
            "architecture_family": "hybrid_linear_attention",
            "dimensions": {
                "block_count": 32,
                "full_attention_layers": 8,
                "kv_heads": 4,
                "attention_heads": 16,
                "attention_head_dimension": 256,
            },
            "memory_profile": {"kv_strategy": "mixed_linear_state_plus_attention_kv"},
        }
        estimate = amcs.estimate_architecture_kv_bytes_per_token(
            profile,
            {
                "block_count": 32,
                "attention_head_count_kv": 4,
                "attention_head_count": 16,
                "embedding_length": 2560,
            },
            cache_precision="f16",
            overhead_ratio=1.0,
        )
        self.assertEqual(estimate["bytes_per_token"], 2 * 8 * 4 * 256 * 2)
        self.assertEqual(estimate["attention_layers"], 8)
        self.assertEqual(estimate["total_layers"], 32)
        self.assertEqual(estimate["head_dimension"], 256)
        self.assertEqual(estimate["recurrent_state"], "backend_managed_not_included")
        self.assertEqual(estimate["confidence"], "architecture_metadata")

    def test_hybrid_kv_estimator_falls_back_when_topology_is_incomplete(self):
        profile = {
            "architecture_family": "hybrid_linear_attention",
            "dimensions": {"block_count": 32, "full_attention_layers": 8, "kv_heads": 4},
            "memory_profile": {"kv_strategy": "mixed_linear_state_plus_attention_kv"},
        }
        estimate = amcs.estimate_architecture_kv_bytes_per_token(
            profile, {"attention_head_count": 16}, fallback_bytes_per_token=192 * 1024,
        )
        self.assertEqual(estimate["bytes_per_token"], 192 * 1024)
        self.assertEqual(estimate["confidence"], "conservative_fallback")
        self.assertEqual(estimate["reason"], "hybrid_attention_head_dimension_unavailable")

    def test_unknown_kv_topology_uses_explicit_conservative_fallback(self):
        result = amcs.estimate_kv_bytes_per_token(
            {"block_count": 32}, cache_precision="f16", fallback_bytes_per_token=256 * 1024,
        )
        self.assertEqual(result["bytes_per_token"], 256 * 1024)
        self.assertEqual(result["confidence"], "conservative_fallback")

    def test_planner_selects_largest_context_under_memory_model_and_application_caps(self):
        gib = 1024 ** 3
        result = amcs.plan_context(
            memory_available_bytes=16 * gib,
            reserve_bytes=1 * gib,
            kv_bytes_per_token=64 * 1024,
            native_context_tokens=32768,
            backend_max_context_tokens=8192,
            application_max_context_tokens=16384,
            minimum_context_tokens=512,
            context_tiers=(512, 1024, 2048, 4096, 8192, 16384),
        )
        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["selected_context_tokens"], 8192)
        self.assertEqual(result["context_ceiling_tokens"], 8192)
        self.assertLessEqual(result["estimated_kv_bytes"], result["kv_safe_budget_bytes"])

    def test_planner_respects_native_context_limit(self):
        gib = 1024 ** 3
        result = amcs.plan_context(
            memory_available_bytes=16 * gib,
            reserve_bytes=1 * gib,
            kv_bytes_per_token=1024,
            native_context_tokens=4096,
            backend_max_context_tokens=8192,
            application_max_context_tokens=16384,
            minimum_context_tokens=2048,
        )
        self.assertEqual(result["selected_context_tokens"], 4096)

    def test_planner_blocks_instead_of_forcing_a_context_above_budget(self):
        result = amcs.plan_context(
            memory_available_bytes=2 * 1024 ** 3,
            reserve_bytes=2 * 1024 ** 3,
            kv_bytes_per_token=1024 * 1024,
            native_context_tokens=8192,
            backend_max_context_tokens=8192,
            application_max_context_tokens=16384,
            minimum_context_tokens=2048,
        )
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["selected_context_tokens"], 0)

    def test_context_candidates_are_largest_first_and_bounded(self):
        self.assertEqual(
            amcs.context_candidates(8192, minimum_context_tokens=1024),
            [8192, 4096, 2048, 1024],
        )

    def test_rejects_invalid_or_boolean_capacity_inputs(self):
        with self.assertRaisesRegex(ValueError, "amcs_invalid_memory_available"):
            amcs.calculate_kv_budget(memory_available_bytes=True)
        with self.assertRaisesRegex(ValueError, "amcs_invalid_target_share"):
            amcs.calculate_kv_budget(memory_available_bytes=1024, target_share=1.5)
        with self.assertRaisesRegex(ValueError, "amcs_unsupported_kv_precision"):
            amcs.estimate_kv_bytes_per_token(
                {"block_count": 1, "attention_head_count_kv": 1,
                 "attention_head_count": 1, "embedding_length": 1},
                cache_precision="unknown",
            )


if __name__ == "__main__":
    unittest.main()
