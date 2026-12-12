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

    def test_requested_context_is_capped_by_local_model_capacity(self):
        self.manager.shutdown()
        self.manager = agent_runtime.AgentRuntimeManager(
            self.temporary.name,
            chat=lambda model, messages, **kwargs: {
                "content": "Executado com orçamento adaptado.",
                "metrics": {},
                "observed_options": kwargs.get("options", {}),
            },
            model_catalog=lambda: ([{"name": "qwen3:4b"}], True),
            context_window=lambda model: 2048,
        )
        profile = self.manager.create_agent({
            "name": "Agente adaptativo",
            "purpose": "Validação de recursos",
            "instructions": "Use o orçamento de inferência fornecido.",
            "model": "qwen3:4b",
            "context_tokens": 16384,
            "output_tokens": 4096,
        })
        queued = self.manager.submit_task(profile["id"], "Execute uma tarefa curta.")
        completed = self.wait_for_run(queued["id"])
        self.assertEqual(completed["status"], "completed", completed.get("error"))
        self.assertEqual(completed["runtime_parameters"]["context_tokens"], 2048)
        self.assertEqual(completed["runtime_parameters"]["output_tokens"], 1024)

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

    def test_unicode_profile_instructions_round_trip_with_utf8_storage(self):
        instructions = "🧠" * 12_000
        profile = self.manager.create_agent({
            "name": "Agente Unicode",
            "purpose": "Teste de persistência UTF-8",
            "instructions": instructions,
            "model": "qwen3:4b",
        })
        loaded = self.manager._load_profile(profile["id"])
        self.assertEqual(loaded["instructions"], instructions)
        self.assertIn(profile["id"], {item["id"] for item in self.manager.list_agents()})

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
        with self.assertRaises(agent_runtime.AgentRuntimeError) as output_error:
            self.manager.update_agent({
                "agent_id": profile["id"], "context_tokens": 2048, "output_tokens": 2048,
            })
        self.assertEqual(output_error.exception.code, "invalid_agent_output_tokens")
        with self.assertRaises(agent_runtime.AgentRuntimeError) as low_output_error:
            self.manager.update_agent({
                "agent_id": profile["id"], "output_tokens": 128,
            })
        self.assertEqual(low_output_error.exception.code, "invalid_agent_output_tokens")
        with self.assertRaises(agent_runtime.AgentRuntimeError) as excessive_error:
            self.manager.update_agent({
                "agent_id": profile["id"], "context_tokens": 32768,
            })
        self.assertEqual(excessive_error.exception.code, "invalid_agent_context_tokens")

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

    def test_queued_task_is_recovered_after_agent_restart(self):
        profile = self.create_profile()
        self.manager.shutdown()
        run_id = agent_runtime.uuid.uuid4().hex
        run = {
            "id": run_id,
            "agent_id": profile["id"],
            "agent_name": profile["name"],
            "model": profile["model"],
            "input": "Tarefa aguardando durante reinício.",
            "output": "",
            "status": "queued",
            "error": "",
            "created_at": agent_runtime._now(),
            "started_at": None,
            "finished_at": None,
            "metrics": {},
            "profile_snapshot": {
                key: profile[key] for key in (
                    "name", "purpose", "instructions", "model",
                    "context_tokens", "output_tokens", "temperature",
                )
            },
        }
        agent_runtime._write_json(self.manager._run_path(run_id), run)
        self.manager = agent_runtime.AgentRuntimeManager(
            self.temporary.name,
            chat=lambda model, messages, **kwargs: {
                "content": "Retomada: " + messages[-1]["content"], "metrics": {},
            },
            model_catalog=lambda: ([{"name": "qwen3:4b"}], True),
        )
        resumed = self.wait_for_run(run_id)
        self.assertEqual(resumed["status"], "completed")
        self.assertIn("Tarefa aguardando", resumed["output"])

    def test_interrupted_running_task_is_not_replayed_after_restart(self):
        profile = self.create_profile()
        self.manager.shutdown()
        run_id = agent_runtime.uuid.uuid4().hex
        run = {
            "id": run_id,
            "agent_id": profile["id"],
            "agent_name": profile["name"],
            "model": profile["model"],
            "input": "Tarefa interrompida.",
            "output": "",
            "status": "running",
            "error": "",
            "created_at": agent_runtime._now(),
            "started_at": agent_runtime._now(),
            "finished_at": None,
            "metrics": {},
            "profile_snapshot": {
                key: profile[key] for key in (
                    "name", "purpose", "instructions", "model",
                    "context_tokens", "output_tokens", "temperature",
                )
            },
        }
        agent_runtime._write_json(self.manager._run_path(run_id), run)
        self.manager = agent_runtime.AgentRuntimeManager(
            self.temporary.name,
            chat=lambda *args, **kwargs: self.fail("Uma tarefa interrupted não pode ser repetida automaticamente."),
            model_catalog=lambda: ([{"name": "qwen3:4b"}], True),
        )
        recovered = self.manager.get_run(run_id)
        self.assertEqual(recovered["status"], "failed")
        self.assertEqual(recovered["error"], "agent_runtime_restarted")

    def test_memory_context_reads_only_a_bounded_tail(self):
        profile = self.create_profile()
        memory_path = self.manager._memory_path(profile["id"])
        for index in range(150):
            self.manager._append_memory(
                profile["id"], agent_runtime.uuid.uuid4().hex,
                "contexto antigo " + str(index),
                "resposta antiga " + str(index),
            )
        loaded = self.manager._read_memory(profile["id"])
        self.assertEqual(len(loaded), agent_runtime.MEMORY_TURNS_TO_LOAD * 2)
        self.assertIn("resposta antiga 149", loaded[-1]["content"])
        self.assertLessEqual(
            max(len(item["content"]) for item in loaded),
            agent_runtime.MAX_MEMORY_MESSAGE_CHARS,
        )

    def test_memory_is_trimmed_to_the_shared_context_budget(self):
        profile = self.create_profile()
        profile = self.manager.update_agent({
            "agent_id": profile["id"],
            "context_tokens": 2048,
            "output_tokens": 512,
        })
        for index in range(4):
            self.manager._append_memory(
                profile["id"], agent_runtime.uuid.uuid4().hex,
                "historical user context " + ("u" * 7_500) + str(index),
                "historical assistant context " + ("a" * 7_500) + str(index),
            )
        messages, effective_context, effective_output = self.manager._build_messages(
            profile,
            "Responda somente com um resumo curto.",
            profile["id"],
        )
        self.assertEqual([item["role"] for item in messages], ["system", "user"])
        plan = agent_runtime.chat_context_budget.plan_chat_context(
            messages, context_tokens=effective_context, output_tokens=effective_output,
        )
        self.assertEqual(plan["status"], "accepted")
        self.assertLessEqual(plan["estimated_total_with_reserve"], 2048)

    def test_profile_storage_rejects_a_symlinked_registry_parent(self):
        profile = self.create_profile()
        registry = self.manager.registry_dir
        backup = registry.with_name("Registry-real")
        outside = Path(self.temporary.name).parent / (Path(self.temporary.name).name + "-outside")
        outside.mkdir()
        self.manager.shutdown()
        registry.rename(backup)
        try:
            registry.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            backup.rename(registry)
            outside.rmdir()
            self.skipTest("Symlinks are unavailable on this platform")
        try:
            # Initialization validates the registry ancestor and refuses the link.
            unexpected_manager = agent_runtime.AgentRuntimeManager(
                self.temporary.name,
                chat=lambda *args, **kwargs: {"content": "ok", "metrics": {}},
                model_catalog=lambda: ([{"name": "qwen3:4b"}], True),
            )
        except agent_runtime.AgentRuntimeError as error:
            self.assertEqual(error.code, "agent_storage_symlink_rejected")
        else:
            unexpected_manager.shutdown()
            self.fail("The manager should reject a symlinked registry directory.")
        finally:
            registry.unlink(missing_ok=True)
            backup.rename(registry)
            outside.rmdir()

    def test_invalid_ids_and_empty_tasks_are_rejected(self):
        with self.assertRaises(agent_runtime.AgentRuntimeError):
            self.manager.get_run("../outside")
        profile = self.create_profile()
        with self.assertRaises(agent_runtime.AgentRuntimeError) as error:
            self.manager.submit_task(profile["id"], " ")
        self.assertEqual(error.exception.code, "invalid_agent_task")


if __name__ == "__main__":
    unittest.main(verbosity=2)
