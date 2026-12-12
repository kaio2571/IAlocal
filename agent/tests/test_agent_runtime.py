import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent_runtime


class AgentRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.calls = []
        self.call_lock = threading.Lock()

        def chat(model, messages, **kwargs):
            with self.call_lock:
                self.calls.append({"model": model, "messages": messages, "kwargs": kwargs})
            return {
                "content": "Resposta do agente para: " + messages[-1]["content"],
                "metrics": {"eval_count": 12},
            }

        self.manager = agent_runtime.AgentRuntimeManager(
            self.temporary.name,
            chat=chat,
            model_catalog=lambda: ([{"name": "qwen3:4b"}, {"name": "qwen3:14b"}], True),
        )

    def tearDown(self):
        self.manager.shutdown()
        self.temporary.cleanup()

    def create_profile(self, name="Agente de teste", model="qwen3:4b"):
        return self.manager.create_agent({
            "name": name,
            "purpose": "Análise técnica",
            "instructions": "Responda com precisão e informe limitações.",
            "model": model,
            "context_tokens": 4096,
            "output_tokens": 512,
            "temperature": 0.2,
        })

    def wait_for_run(self, run_id, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = self.manager.get_run(run_id)
            if run["status"] in {"completed", "failed"}:
                return run
            time.sleep(0.02)
        self.fail("A tarefa do agente não terminou dentro do limite do teste.")

    def test_profiles_have_no_configured_count_ceiling(self):
        for index in range(30):
            self.create_profile("Perfil " + str(index))
        agents = self.manager.list_agents()
        self.assertEqual(len(agents), 30)
        status = self.manager.runtime_status()
        self.assertIsNone(status["agent_count_limit"])
        self.assertIsNone(status["queue_limit"])

    def test_profile_survives_a_new_manager_instance(self):
        profile = self.create_profile()
        self.manager.shutdown()
        second = agent_runtime.AgentRuntimeManager(
            self.temporary.name,
            chat=lambda model, messages, **kwargs: {"content": "ok", "metrics": {}},
            model_catalog=lambda: ([{"name": "qwen3:4b"}], True),
        )
        try:
            loaded = second.list_agents()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["id"], profile["id"])
            self.assertEqual(loaded[0]["model"], "qwen3:4b")
        finally:
            second.shutdown()

    def test_task_executes_and_is_persisted(self):
        profile = self.create_profile()
        queued = self.manager.submit_task(profile["id"], "Explique a memória RAM.")
        self.assertEqual(queued["status"], "queued")
        completed = self.wait_for_run(queued["id"])
        self.assertEqual(completed["status"], "completed")
        self.assertIn("memória RAM", completed["output"])
        self.assertEqual(completed["metrics"]["eval_count"], 12)
        run_file = Path(self.temporary.name) / "Agents" / "Runtime" / "runs" / (queued["id"] + ".json")
        self.assertTrue(run_file.is_file())
        self.assertEqual(json.loads(run_file.read_text(encoding="utf-8"))["status"], "completed")

    def test_memory_is_isolated_per_agent_and_reused_by_same_agent(self):
        first = self.create_profile("Primeiro")
        second = self.create_profile("Segundo")
        first_run = self.manager.submit_task(first["id"], "Contexto privado do primeiro agente.")
        self.assertEqual(self.wait_for_run(first_run["id"])["status"], "completed")
        second_run = self.manager.submit_task(second["id"], "Nova tarefa independente.")
        self.assertEqual(self.wait_for_run(second_run["id"])["status"], "completed")
        first_again = self.manager.submit_task(first["id"], "Continue o trabalho anterior.")
        self.assertEqual(self.wait_for_run(first_again["id"])["status"], "completed")

        self.assertEqual(len(self.calls), 3)
        second_messages = self.calls[1]["messages"]
        self.assertFalse(any("Contexto privado do primeiro agente." in item["content"] for item in second_messages))
        third_messages = self.calls[2]["messages"]
        self.assertTrue(any("Contexto privado do primeiro agente." in item["content"] for item in third_messages))

    def test_profile_update_preserves_identity_and_validates_parameters(self):
        profile = self.create_profile()
        updated = self.manager.update_agent({
            "agent_id": profile["id"],
            "purpose": "Revisão de arquitetura",
            "temperature": 0.4,
        })
        self.assertEqual(updated["id"], profile["id"])
        self.assertEqual(updated["purpose"], "Revisão de arquitetura")
        self.assertEqual(updated["model"], "qwen3:4b")
        with self.assertRaises(agent_runtime.AgentRuntimeError) as error:
            self.manager.update_agent({"agent_id": profile["id"], "context_tokens": 10})
        self.assertEqual(error.exception.code, "invalid_agent_context_tokens")

    def test_model_must_be_installed_and_ollama_must_be_online(self):
        with self.assertRaises(agent_runtime.AgentRuntimeError) as missing:
            self.create_profile(model="model-not-installed:latest")
        self.assertEqual(missing.exception.code, "agent_model_not_available")

        offline = agent_runtime.AgentRuntimeManager(
            self.temporary.name + "-offline",
            chat=lambda *args, **kwargs: {"content": "never"},
            model_catalog=lambda: ([], False),
        )
        try:
            with self.assertRaises(agent_runtime.AgentRuntimeError) as error:
                offline.create_agent({
                    "name": "Offline", "purpose": "Testes", "instructions": "Testes",
                    "model": "qwen3:4b",
                })
            self.assertEqual(error.exception.code, "ollama_unavailable")
        finally:
            offline.shutdown()

    def test_delete_refuses_agents_with_pending_tasks(self):
        started = threading.Event()
        release = threading.Event()

        def blocking_chat(model, messages, **kwargs):
            started.set()
            release.wait(3)
            return {"content": "Finalizado", "metrics": {}}

        self.manager.shutdown()
        self.manager = agent_runtime.AgentRuntimeManager(
            self.temporary.name,
            chat=blocking_chat,
            model_catalog=lambda: ([{"name": "qwen3:4b"}], True),
        )
        profile = self.create_profile()
        queued = self.manager.submit_task(profile["id"], "Tarefa demorada.")
        self.assertTrue(started.wait(2))
        with self.assertRaises(agent_runtime.AgentRuntimeError) as error:
            self.manager.delete_agent(profile["id"])
        self.assertEqual(error.exception.code, "agent_has_pending_tasks")
        release.set()
        self.assertEqual(self.wait_for_run(queued["id"])["status"], "completed")
        self.assertTrue(self.manager.delete_agent(profile["id"])["deleted"])
        self.assertEqual(self.manager.list_agents(), [])

    def test_invalid_ids_and_empty_tasks_are_rejected(self):
        with self.assertRaises(agent_runtime.AgentRuntimeError):
            self.manager.get_run("../outside")
        profile = self.create_profile()
        with self.assertRaises(agent_runtime.AgentRuntimeError) as error:
            self.manager.submit_task(profile["id"], " ")
        self.assertEqual(error.exception.code, "invalid_agent_task")


if __name__ == "__main__":
    unittest.main(verbosity=2)
