# SPDX-License-Identifier: GPL-2.0-only
"""Regression tests for the extracted Agent team planning service."""
from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agents_runtime
from backend.agents.team_orchestrator import TeamOrchestrator
from backend.agents.team_planning import TeamPlanningService


class TeamPlanningServiceTests(unittest.TestCase):
    @staticmethod
    def make_service(selector, *, error_type=None):
        return TeamPlanningService(
            select_auto_model=selector,
            error_type=error_type or agents_runtime.AgentWorkspaceError,
            max_team_parallelism=agents_runtime.MAX_TEAM_PARALLELISM,
            max_team_specialists=agents_runtime.MAX_TEAM_SPECIALISTS,
            model_pattern=agents_runtime.MODEL_RE,
            fit_agent_generation_context=agents_runtime._fit_agent_generation_context,
            resolve_model_context_window=agents_runtime._resolve_model_context_window,
            valid_text=agents_runtime._valid_text,
        )

    def test_model_selection_is_injected_and_used_for_direct_software_policy(self):
        available_models = [{
            "name": "qwen3:4b",
            "ready": True,
            "size_bytes": 2 * 1024**3,
            "backend": "ollama",
        }]
        resource_snapshot = {
            "cpu": {"logical_threads": 12},
            "memory": {"available_bytes": 16 * 1024**3},
            "gpus": [],
        }
        selector = mock.Mock(return_value={
            "name": "qwen3:4b",
            "policy": "injected_test_policy",
            "execution_mode": "ollama_auto",
        })
        service = self.make_service(selector)
        coordinator = {
            "id": "a" * 32,
            "model": "removed-model:latest",
            "context_tokens": 4096,
        }
        engineer = {
            "id": "b" * 32,
            "preset_id": "engenheiro-software",
            "name": "Engenheiro de Software",
            "role": "Engenharia de software",
            "description": "Implementação e correção.",
        }
        generate = mock.Mock(side_effect=AssertionError(
            "Simple software requests should use the direct policy planner"
        ))

        plan, source, metrics = service._plan_team(
            coordinator,
            [engineer],
            "Crie um jogo simples em HTML com botão de contagem.",
            available_models=available_models,
            generate=generate,
            resource_snapshot=resource_snapshot,
            requested_model="auto",
        )

        self.assertEqual(plan["assignments"][0]["agent_id"], engineer["id"])
        self.assertEqual(metrics["selected_model"], "qwen3:4b")
        self.assertEqual(metrics["model_selection_policy"], "injected_test_policy")
        self.assertEqual(source, "policy_direct_engineer")
        generate.assert_not_called()
        selector.assert_called_once_with(
            available_models,
            resource_snapshot=resource_snapshot,
            context_window_resolver=None,
            context_tokens=4096,
            return_details=True,
        )

    def test_planner_uses_the_injected_error_contract(self):
        class InjectedPlannerError(RuntimeError):
            def __init__(self, code, status=400, *, diagnostics=None):
                super().__init__(code)
                self.code = code
                self.status = status
                self.diagnostics = diagnostics or {}

        service = self.make_service(mock.Mock(), error_type=InjectedPlannerError)
        with self.assertRaises(InjectedPlannerError) as caught:
            service._plan_team(
                {"id": "a" * 32, "context_tokens": 4096},
                [],
                "Analise a arquitetura do projeto.",
                available_models=[{"name": "qwen3:4b", "ready": True, "backend": "ollama"}],
                generate=mock.Mock(),
                requested_model="invalid model name",
            )
        self.assertEqual(caught.exception.code, "invalid_agent_team_model")
        self.assertEqual(caught.exception.status, 400)

    def test_workspace_static_planning_facade_delegates_without_changing_arguments(self):
        message = "Prepare um roadmap de desenvolvimento."
        with mock.patch.object(
            TeamPlanningService,
            "_is_planning_request",
            return_value=True,
        ) as classify:
            result = agents_runtime.AgentWorkspace._is_planning_request(message)

        self.assertTrue(result)
        classify.assert_called_once_with(message)

    def test_workspace_plan_facade_passes_the_workspace_model_selector(self):
        selector = mock.Mock()
        workspace = SimpleNamespace(_select_auto_model=selector)
        coordinator = {"preset_id": "coordenador"}
        specialists = [{"id": "researcher-1"}]
        message = "Planeje a execução do projeto."
        models = [{"name": "qwen3:4b"}]
        generate = mock.Mock()
        expected = ({"objective": "ok", "assignments": []}, "test", {})

        with mock.patch.object(
            TeamPlanningService,
            "_plan_team",
            return_value=expected,
        ) as run:
            result = agents_runtime.AgentWorkspace._plan_team(
                workspace,
                coordinator,
                specialists,
                message,
                available_models=models,
                generate=generate,
            )

        self.assertIs(result, expected)
        run.assert_called_once_with(
            coordinator,
            specialists,
            message,
            available_models=models,
            generate=generate,
            context_window_resolver=None,
            resource_snapshot=None,
            cancel_event=None,
            admission_context_tokens=None,
            requested_model="auto",
            attachment_security_context="",
            artifact_intent_message=None,
        )

    def test_orchestrator_injects_all_runtime_contracts_lazily(self):
        selector = mock.Mock()
        workspace = SimpleNamespace(_select_auto_model=selector)
        orchestrator = TeamOrchestrator(workspace)

        self.assertIsNone(orchestrator._planning)
        planning = orchestrator._planning_service()

        self.assertIs(planning, orchestrator._planning)
        self.assertIs(planning._select_auto_model, selector)
        self.assertIs(planning._error_type, agents_runtime.AgentWorkspaceError)
        self.assertEqual(planning._max_team_parallelism, agents_runtime.MAX_TEAM_PARALLELISM)
        self.assertEqual(planning._max_team_specialists, agents_runtime.MAX_TEAM_SPECIALISTS)
        self.assertIs(planning._model_pattern, agents_runtime.MODEL_RE)
        self.assertIs(planning._fit_agent_generation_context, agents_runtime._fit_agent_generation_context)
        self.assertIs(planning._resolve_model_context_window, agents_runtime._resolve_model_context_window)
        self.assertIs(planning._valid_text, agents_runtime._valid_text)

    def test_planning_module_has_no_runtime_import_edge(self):
        module_path = Path(__file__).resolve().parents[1] / "backend" / "agents" / "team_planning.py"
        tree = ast.parse(module_path.read_text(encoding="utf-8"))
        runtime_imports = [
            node for node in ast.walk(tree)
            if (isinstance(node, ast.ImportFrom) and node.module == "agents_runtime")
            or (isinstance(node, ast.Import) and any(alias.name == "agents_runtime" for alias in node.names))
        ]
        self.assertEqual(runtime_imports, [])


if __name__ == "__main__":
    unittest.main()
