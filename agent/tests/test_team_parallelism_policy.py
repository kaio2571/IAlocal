# SPDX-License-Identifier: GPL-2.0-only
"""Focused tests for Agent team concurrency admission policy."""
from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agents_runtime
from backend.agents.team_parallelism import TeamParallelismPolicy


class TeamParallelismPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = TeamParallelismPolicy(
            error_type=agents_runtime.AgentWorkspaceError,
            max_team_parallelism=agents_runtime.MAX_TEAM_PARALLELISM,
        )

    @staticmethod
    def cpu_snapshot(available_ram_gib=48, *, gpus=None):
        return {
            "cpu": {"logical_threads": 12},
            "memory": {"available_bytes": available_ram_gib * 1024**3},
            "gpus": list(gpus or []),
        }

    @staticmethod
    def host_admission():
        return {
            "estimated_host_weight_bytes": 2 * 1024**3,
            "estimated_kv_bytes": 1 * 1024**3,
            "runtime_headroom_bytes": 512 * 1024**2,
            "gpu_fit": False,
        }

    def test_missing_admission_evidence_keeps_execution_serial(self):
        workers, details = self.policy.resolve(
            self.cpu_snapshot(), "auto", 3, server_parallelism=3, model_admission={},
        )
        self.assertEqual(workers, 1)
        self.assertEqual(details["reason"], "parallel_memory_admission_unavailable")

    def test_cpu_only_parallelism_requires_host_budget_evidence(self):
        workers, details = self.policy.resolve(
            self.cpu_snapshot(), "auto", 3, server_parallelism=2, model_admission=self.host_admission(),
        )
        self.assertEqual(workers, 2)
        self.assertEqual(details["reason"], "ollama_parallel_slots_and_memory_budget_confirmed")
        self.assertEqual(details["estimated_kv_bytes_per_slot"], 1024**3)

    def test_low_host_memory_reduces_safe_concurrency(self):
        workers, details = self.policy.resolve(
            self.cpu_snapshot(available_ram_gib=6), "auto", 3,
            server_parallelism=2, model_admission=self.host_admission(),
        )
        self.assertEqual(workers, 1)
        self.assertEqual(details["safe_memory_limit"], 1)

    def test_partial_gpu_offload_forces_serial_inference(self):
        gpu = [{"name": "GPU", "vram_free_bytes": 4 * 1024**3}]
        workers, details = self.policy.resolve(
            self.cpu_snapshot(gpus=gpu), "auto", 3, server_parallelism=2,
            model_admission=self.host_admission(),
        )
        self.assertEqual(workers, 1)
        self.assertEqual(details["reason"], "gpu_partial_offload_requires_serial_inference")

    def test_verified_host_and_gpu_budgets_bound_parallelism(self):
        gpu = [{"name": "GPU", "vram_free_bytes": 20 * 1024**3}]
        admission = {
            **self.host_admission(),
            "gpu_fit": True,
            "gpu_memory_budget_bytes": 24 * 1024**3,
            "gpu_memory_reserve_bytes": 2 * 1024**3,
            "estimated_gpu_weight_bytes": 4 * 1024**3,
        }
        workers, details = self.policy.resolve(
            self.cpu_snapshot(gpus=gpu), "auto", 3, server_parallelism=3, model_admission=admission,
        )
        self.assertEqual(workers, 3)
        self.assertEqual(details["reason"], "ollama_parallel_slots_and_memory_budget_confirmed")

    def test_invalid_request_preserves_injected_agent_error_contract(self):
        with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
            self.policy.resolve(self.cpu_snapshot(), [1, 2], 3)
        self.assertEqual(caught.exception.code, "invalid_agent_team_parallelism")
        self.assertEqual(caught.exception.status, 400)

    def test_policy_module_does_not_import_runtime(self):
        source = Path(__file__).resolve().parents[1] / "backend" / "agents" / "team_parallelism.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        runtime_imports = [
            node for node in ast.walk(tree)
            if (isinstance(node, ast.ImportFrom) and node.module == "agents_runtime")
            or (isinstance(node, ast.Import) and any(alias.name == "agents_runtime" for alias in node.names))
        ]
        self.assertEqual(runtime_imports, [])


if __name__ == "__main__":
    unittest.main()
