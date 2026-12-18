import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adaptive_memory_controller
import model_runtime_lifecycle


class EmbeddingAdmissionTests(unittest.TestCase):
    def test_admission_uses_shared_host_and_agent_cgroup_budgets(self):
        memory = {
            "available_bytes": 16 * 1024 ** 3,
            "total_bytes": 16 * 1024 ** 3,
            "swap_available_bytes": 4 * 1024 ** 3,
            "swap_total_bytes": 4 * 1024 ** 3,
        }
        cgroup = {
            "available": True,
            "current_bytes": 256 * 1024 ** 2,
            "high_bytes": 3 * 1024 ** 3,
            "max_bytes": 4 * 1024 ** 3,
            "pressure": {"avg10": 0.0},
        }
        plan = adaptive_memory_controller.plan_embedding_admission(
            model_size_bytes=600 * 1024 ** 2,
            source_size_bytes=100 * 1024 ** 2,
            memory_snapshot=memory,
            cgroup_snapshot=cgroup,
        )
        self.assertTrue(plan["admitted"])
        self.assertEqual(plan["gpu_memory_status"], "not_estimated_by_amcs")
        self.assertGreaterEqual(plan["safe_budget_bytes"], plan["minimum_headroom_bytes"])

    def test_insufficient_host_memory_blocks_embedding(self):
        memory = {
            "available_bytes": 1024 ** 3,
            "total_bytes": 16 * 1024 ** 3,
        }
        plan = adaptive_memory_controller.plan_embedding_admission(
            model_size_bytes=700 * 1024 ** 2,
            source_size_bytes=100 * 1024 ** 2,
            memory_snapshot=memory,
            cgroup_snapshot={"available": False},
        )
        self.assertFalse(plan["admitted"])
        self.assertIn("host_memory_headroom_insufficient", plan["reasons"])

    def test_agent_cgroup_memory_high_blocks_auxiliary_model_work(self):
        memory = {
            "available_bytes": 16 * 1024 ** 3,
            "total_bytes": 16 * 1024 ** 3,
        }
        cgroup = {
            "available": True,
            "current_bytes": 3 * 1024 ** 3,
            "high_bytes": 3 * 1024 ** 3,
            "max_bytes": 4 * 1024 ** 3,
            "pressure": {"avg10": 1.0},
        }
        plan = adaptive_memory_controller.plan_embedding_admission(
            model_size_bytes=300 * 1024 ** 2,
            source_size_bytes=10 * 1024 ** 2,
            memory_snapshot=memory,
            cgroup_snapshot=cgroup,
        )
        self.assertFalse(plan["admitted"])
        self.assertIn("agent_cgroup_memory_high_reached", plan["reasons"])

    def test_exclusive_runtime_lease_reuses_existing_generation_barrier(self):
        with model_runtime_lifecycle.exclusive_runtime_lease(timeout=1.0):
            snapshot = model_runtime_lifecycle.state_snapshot()
            self.assertTrue(snapshot["switching"])
            with self.assertRaises(RuntimeError):
                with model_runtime_lifecycle.generation_lease(timeout=0.0):
                    pass
        self.assertFalse(model_runtime_lifecycle.state_snapshot()["switching"])


if __name__ == "__main__":
    unittest.main()
