# SPDX-License-Identifier: GPL-2.0-only
import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simple_agent import (
    DEFAULT_INSTRUCTIONS,
    MAX_HISTORY_MESSAGES,
    SimpleAgentError,
    SimpleAgentStore,
)


class SimpleAgentStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SimpleAgentStore(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_default_agent_is_created_once_and_persisted(self):
        first = self.store.ensure_default_agent()
        second = self.store.ensure_default_agent()
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["model"], "auto")
        self.assertEqual(first["instructions"], DEFAULT_INSTRUCTIONS)
        self.assertEqual(len(self.store.list_agents()), 1)

    def test_create_agent_persists_profile(self):
        profile = self.store.create_agent(
            "Revisor", "qwen3:4b", "Revise textos e explique as alterações."
        )
        reopened = SimpleAgentStore(self.temp.name)
        self.assertEqual(reopened.get_agent(profile["id"])["name"], "Revisor")
        self.assertEqual(reopened.get_agent(profile["id"])["model"], "qwen3:4b")

    def test_rejects_invalid_profile_and_traversal_identifier(self):
        with self.assertRaises(SimpleAgentError):
            self.store.create_agent("../invasivo", "auto", "Instruções")
        with self.assertRaises(SimpleAgentError):
            self.store.create_agent("Agente", "../../etc/passwd", "Instruções")
        with self.assertRaises(SimpleAgentError):
            self.store.get_agent("../../etc/passwd")

    def test_run_resolves_automatic_model_and_persists_memory(self):
        agent = self.store.ensure_default_agent()
        seen = {}

        def chat(model, messages):
            seen["model"] = model
            seen["messages"] = messages
            return {"content": "Olá! Sou seu agente local.", "metrics": {"eval_count": 7}}

        result = self.store.run(
            agent["id"], "Quem é você?",
            resolve_model=lambda: "qwen3:4b",
            chat=chat,
        )
        self.assertEqual(result["model"], "qwen3:4b")
        self.assertEqual(result["reply"], "Olá! Sou seu agente local.")
        self.assertEqual(seen["messages"][-1], {"role": "user", "content": "Quem é você?"})
        history = self.store.read_history(agent["id"])
        self.assertEqual(len(history), 2)
        self.assertEqual(history[-1]["role"], "assistant")

    def test_next_turn_receives_previous_conversation(self):
        agent = self.store.ensure_default_agent()
        calls = []

        def chat(_model, messages):
            calls.append(messages)
            return {"content": f"resposta {len(calls)}"}

        resolve = lambda: "qwen3:4b"
        self.store.run(agent["id"], "Primeira pergunta", resolve_model=resolve, chat=chat)
        self.store.run(agent["id"], "Segunda pergunta", resolve_model=resolve, chat=chat)
        self.assertEqual(calls[1][-3]["content"], "Primeira pergunta")
        self.assertEqual(calls[1][-2]["content"], "resposta 1")

    def test_failed_generation_does_not_persist_user_turn(self):
        agent = self.store.ensure_default_agent()

        def fail(_model, _messages):
            raise RuntimeError("provider_failed")

        with self.assertRaises(RuntimeError):
            self.store.run(
                agent["id"], "Pergunta sem resposta",
                resolve_model=lambda: "qwen3:4b",
                chat=fail,
            )
        self.assertEqual(self.store.read_history(agent["id"]), [])

    def test_history_is_bounded(self):
        agent = self.store.ensure_default_agent()

        def chat(_model, messages):
            return {"content": "ok"}

        for index in range(10):
            self.store.run(
                agent["id"], f"pergunta {index}",
                resolve_model=lambda: "qwen3:4b",
                chat=chat,
            )
        history = self.store.read_history(agent["id"])
        self.assertEqual(len(history), MAX_HISTORY_MESSAGES)
        self.assertEqual(history[0]["content"], "pergunta 2")

    def test_invalid_registry_is_reported_not_overwritten(self):
        self.store.registry_path.parent.mkdir(parents=True)
        self.store.registry_path.write_text("{invalid", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.store.ensure_default_agent()
        self.assertEqual(self.store.registry_path.read_text(encoding="utf-8"), "{invalid")


if __name__ == "__main__":
    unittest.main()
