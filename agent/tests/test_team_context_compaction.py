import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agents_runtime


class TeamRoutingAndContextTests(unittest.TestCase):
    def test_trivial_conversation_classifier_is_exact_and_conservative(self):
        self.assertTrue(agents_runtime.AgentWorkspace._is_trivial_conversation_message("oi"))
        self.assertTrue(agents_runtime.AgentWorkspace._is_trivial_conversation_message("Olá!"))
        self.assertTrue(agents_runtime.AgentWorkspace._is_trivial_conversation_message("bom dia"))
        self.assertFalse(
            agents_runtime.AgentWorkspace._is_trivial_conversation_message(
                "oi, analise a arquitetura dos agentes"
            )
        )
        self.assertFalse(
            agents_runtime.AgentWorkspace._is_trivial_conversation_message(
                "oi, pode corrigir o backend?"
            )
        )
        self.assertFalse(agents_runtime.AgentWorkspace._is_trivial_conversation_message("sim"))
        self.assertFalse(agents_runtime.AgentWorkspace._is_trivial_conversation_message("ok"))

    def test_greeting_fast_path_does_not_call_a_model_or_create_agent_runs(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()

            def unexpected_inference(*_args, **_kwargs):
                raise AssertionError("trivial_conversation_must_not_infer")

            result = workspace.run_team(
                "oi",
                available_models=[],
                generate=unexpected_inference,
                max_parallel="auto",
            )
            session = result["session"]
            self.assertTrue(result["success"])
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["plan_source"], "direct_conversation_fast_path")
            self.assertEqual(session["model_execution"]["inference_count"], 0)
            self.assertEqual(session["agent_runs"], [])
            self.assertIn("O Zyphon está pronto", session["final_output"])

    def test_planner_fallback_uses_one_owner_for_unclassified_work(self):
        specialists = [
            {"id": "a" * 32, "preset_id": "pesquisador-tecnico", "name": "Pesquisador"},
            {"id": "b" * 32, "preset_id": "engenheiro-software", "name": "Engenheiro"},
            {"id": "c" * 32, "preset_id": "analista-hardware", "name": "Hardware"},
        ]
        assignments = agents_runtime.AgentWorkspace._team_fallback_tasks(
            specialists, "Explique um conceito sem solicitar implementação."
        )
        self.assertEqual(len(assignments), 1)
        self.assertEqual(assignments[0]["agent_id"], "a" * 32)

    def test_synthesis_packet_is_bounded_and_keeps_provenance(self):
        user_message = "Implemente o fluxo X e valide os requisitos principais."
        packet = agents_runtime.AgentWorkspace._build_team_synthesis_input(
            user_message=user_message,
            plan={
                "objective": "Implementar fluxo X",
                "assignments": [{
                    "agent_id": "a" * 32,
                    "task": "Implementar e validar fluxo X",
                    "deliverable": "Código e testes",
                    "acceptance_criteria": ["Fluxo funciona", "Falhas tratadas"],
                }],
            },
            reports=[{
                "agent": "Engenheiro",
                "preset_id": "engenheiro-software",
                "run_id": "b" * 32,
                "status": "completed",
                "report": "RESULTADO_VERIFICAVEL " + ("detalhe técnico " * 500),
            }],
            failed_reports=[{
                "agent": "Auditor",
                "error": "chat_context_budget_exceeded",
            }],
            audit_text='{"verdict":"revise","summary":"Um ponto precisa de correção.","findings":[],"must_fix":["Adicionar validação"]}',
            artifacts=[{
                "filename": "index.html",
                "sha256": "c" * 64,
                "validation": {"status": "passed"},
            }],
            maximum_chars=4_000,
        )
        self.assertLessEqual(len(packet), 4_000)
        self.assertIn(user_message, packet)
        self.assertIn("b" * 32, packet)
        self.assertIn("RESULTADO_VERIFICAVEL", packet)
        self.assertIn("revise", packet)
        self.assertIn("index.html", packet)
        self.assertIn("excerpt_only", packet)
        self.assertNotIn("RESULTADO_VERIFICAVEL " + ("detalhe técnico " * 500), packet)

    def test_audit_retry_packet_compaction_reduces_actual_evidence_payload(self):
        arguments = {
            "user_message": "Requisito de validação. " * 90,
            "plan": {
                "objective": "Auditar execução e evidências. " * 20,
                "assignments": [{
                    "agent_id": "a" * 32,
                    "task": "Verifique requisitos e riscos. " * 20,
                    "deliverable": "Relatório fundamentado. " * 20,
                    "depends_on": [],
                    "acceptance_criteria": ["Validar entrada. " * 10, "Validar saída. " * 10],
                }],
            },
            "reports": [{
                "agent_id": "b" * 32,
                "run_id": "c" * 32,
                "agent": "Pesquisador Técnico",
                "role": "Pesquisa",
                "status": "completed",
                "report": "Evidência e resultado. " * 80,
            }],
            "failed_reports": [],
            "artifacts": [{
                "artifact_id": "d" * 32,
                "source_agent_id": "b" * 32,
                "filename": "index.html",
                "size_bytes": 8192,
                "sha256": "e" * 64,
                "validation": {"status": "passed"},
                "content": "<html>" + ("conteudo " * 100) + "</html>",
            }],
            "review_round": 1,
            "artifact_scan": None,
            "maximum_chars": 18_000,
        }
        standard = agents_runtime.AgentWorkspace._build_team_audit_input(**arguments)
        compact = agents_runtime.AgentWorkspace._build_team_audit_input(**arguments, compact=True)
        self.assertLess(len(compact), len(standard))
        self.assertIn("b" * 32, compact)
        self.assertIn("index.html", compact)
        self.assertIn("REVISÃO CRUZADA DA EQUIPE", compact)

    def test_synthesis_builder_rejects_impossible_budget_instead_of_silently_dropping_provenance(self):
        with self.assertRaises(ValueError) as caught:
            agents_runtime.AgentWorkspace._build_team_synthesis_input(
                user_message="Tarefa",
                plan={},
                reports=[],
                failed_reports=[],
                audit_text="",
                maximum_chars=100,
            )
        self.assertEqual(str(caught.exception), "invalid_team_synthesis_context_budget")


if __name__ == "__main__":
    unittest.main()
