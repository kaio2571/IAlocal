import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agents_runtime
from backend.agents.team_planning import TeamPlanningService


class TeamPlanningServiceTests(unittest.TestCase):
    def make_service(self, selector=None):
        return TeamPlanningService(
            error_type=agents_runtime.AgentWorkspaceError,
            model_pattern=agents_runtime.MODEL_RE,
            max_team_specialists=agents_runtime.MAX_TEAM_SPECIALISTS,
            select_auto_model=selector or (
                lambda ready, **_kwargs: {"name": ready[0]["name"], "policy": "test_injected_admission"}
            ),
            valid_text=agents_runtime._valid_text,
            resolve_model_context_window=agents_runtime._resolve_model_context_window,
            fit_agent_generation_context=agents_runtime._fit_agent_generation_context,
        )

    def test_simple_software_request_uses_injected_admission_without_planner_inference(self):
        selections = []

        def select_model(ready, **kwargs):
            selections.append({"ready": ready, "kwargs": kwargs})
            return {"name": "qwen3.5:9b", "policy": "injected_memory_admission"}

        service = self.make_service(select_model)
        coordinator = {"id": "c" * 32, "context_tokens": 4096, "output_tokens": 1536, "temperature": 0.2}
        engineer = {
            "id": "e" * 32,
            "preset_id": "engenheiro-software",
            "name": "Engenheiro de Software",
            "role": "Engenharia de software",
        }

        def unexpected_generate(*_args, **_kwargs):
            raise AssertionError("direct_engineer_policy_must_not_invoke_coordinator_planner")

        plan, source, metrics = service.plan(
            coordinator,
            [engineer],
            "me gere uma calculadora",
            available_models=[{"name": "qwen3.5:9b", "ready": True, "backend": "ollama"}],
            generate=unexpected_generate,
            resource_snapshot={"memory": {"available_bytes": 8 * 1024**3}, "gpus": []},
        )

        self.assertEqual(source, "policy_direct_engineer")
        self.assertEqual(len(plan["assignments"]), 1)
        self.assertEqual(plan["assignments"][0]["agent_id"], engineer["id"])
        self.assertEqual(metrics["selected_model"], "qwen3.5:9b")
        self.assertEqual(metrics["model_admission"]["policy"], "injected_memory_admission")
        self.assertEqual(len(selections), 1)
        self.assertEqual(selections[0]["kwargs"]["context_tokens"], 4096)

    def test_invalid_model_is_rejected_by_the_injected_error_contract(self):
        service = self.make_service()
        coordinator = {"id": "c" * 32, "context_tokens": 4096}
        with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
            service.plan(
                coordinator,
                [],
                "Analise a arquitetura da equipe.",
                available_models=[],
                generate=lambda *_args, **_kwargs: {},
                requested_model="not a valid model",
            )
        self.assertEqual(caught.exception.code, "invalid_agent_team_model")

    def test_planning_and_implementation_intent_are_distinguished(self):
        service = self.make_service()
        self.assertTrue(service._is_planning_request("Crie um plano de desenvolvimento de um aplicativo."))
        self.assertFalse(service._is_software_artifact_request("Crie um plano de desenvolvimento de um aplicativo."))
        self.assertTrue(service._is_software_artifact_request("Implemente um aplicativo em Python."))
        self.assertFalse(service._is_software_artifact_request("Explique como funciona uma calculadora."))

    def test_fallback_plan_assigns_one_accountable_owner_for_unclassified_work(self):
        service = self.make_service()
        specialists = [
            {"id": "a" * 32, "preset_id": "pesquisador-tecnico", "name": "Pesquisador"},
            {"id": "b" * 32, "preset_id": "engenheiro-software", "name": "Engenheiro"},
            {"id": "c" * 32, "preset_id": "analista-hardware", "name": "Hardware"},
        ]
        assignments = service._team_fallback_tasks(
            specialists, "Explique um conceito sem solicitar implementação."
        )
        self.assertEqual(len(assignments), 1)
        self.assertEqual(assignments[0]["agent_id"], "a" * 32)


if __name__ == "__main__":
    unittest.main()
