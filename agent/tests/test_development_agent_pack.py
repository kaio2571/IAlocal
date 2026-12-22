from __future__ import annotations
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_context_budget
import development_agent_pack as pack


class DevelopmentAgentPackTests(unittest.TestCase):
    def models(self):
        return [{"name": x["id"], "size_bytes": 1024} for x in pack.MODEL_SPECS]

    def test_model_entry_requires_all_exact_models(self):
        entry = pack.model_entry(self.models()[:-1], online=True)
        self.assertFalse(entry["ready"])
        self.assertEqual(entry["backend"], "agent-pack")
        self.assertIn(pack.MODEL_SPECS[-1]["id"], entry["availability_detail"])

    def test_model_entry_requires_online_ollama(self):
        self.assertTrue(pack.model_entry(self.models(), online=True)["ready"])
        self.assertFalse(pack.model_entry(self.models(), online=False)["ready"])

    def test_pipeline_order_handoffs_and_unload(self):
        calls, statuses = [], []
        outputs = {
            pack.MODEL_SPECS[4]["id"]: "plan",
            pack.MODEL_SPECS[3]["id"]: "logic",
            pack.MODEL_SPECS[0]["id"]: "ui",
            pack.MODEL_SPECS[1]["id"]: "js",
            pack.MODEL_SPECS[2]["id"]: "audit",
        }
        active = 0
        maximum_active = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal active, maximum_active
            active += 1
            maximum_active = max(maximum_active, active)
            calls.append({"model": model, "messages": messages, **kwargs})
            try:
                return {"content": outputs[model]}
            finally:
                active -= 1

        result = pack.run_pack(
            [{"role": "user", "content": "Crie uma página web."}],
            self.models(), generate=fake_generate, on_status=statuses.append)
        expected = [pack.MODEL_SPECS[i]["id"] for i in (4, 3, 0, 1, 2)]
        self.assertEqual([x["model"] for x in calls], expected)
        self.assertTrue(all(x["keep_alive"] == 0 for x in calls))
        self.assertEqual(maximum_active, 1)
        self.assertEqual(result["content"], "audit")
        self.assertEqual(result["resident_model_limit"], 1)
        self.assertEqual(len(statuses), 10)
        for index, value in enumerate(("plan", "logic", "ui", "js"), start=1):
            self.assertIn(value, calls[index]["messages"][-1]["content"])

    def test_nemotron_is_cpu_only_until_hardware_profile_is_validated(self):
        calls = []
        def fake_generate(model, messages, **kwargs):
            calls.append((model, kwargs["options"]))
            return {"content": "ok"}
        pack.run_pack([{"role": "user", "content": "Revise."}],
                      self.models(), generate=fake_generate)
        options = next(opts for model, opts in calls if model == pack.MODEL_SPECS[2]["id"])
        self.assertEqual(options["num_gpu"], 0)

    def test_pipeline_holds_one_lifecycle_lease_across_all_five_specialists(self):
        from model_runtime_lifecycle import state_snapshot

        observed_leases = []

        def fake_generate(model, messages, **kwargs):
            observed_leases.append(state_snapshot()["active_generations"])
            return {"content": "ok"}

        pack.run_pack(
            [{"role": "user", "content": "Implemente a tarefa solicitada."}],
            self.models(),
            generate=fake_generate,
        )
        self.assertEqual(len(observed_leases), 5)
        self.assertTrue(all(value == 1 for value in observed_leases))
        self.assertEqual(state_snapshot()["active_generations"], 0)

    def test_pipeline_adapts_context_and_compacts_handoffs_without_dropping_request(self):
        calls = []
        selected_models = []

        def context_window(model):
            selected_models.append(model)
            return 4096

        def fake_generate(model, messages, **kwargs):
            calls.append({"model": model, "messages": messages, **kwargs})
            return {"content": model + " · handoff técnico " + ("detalhe " * 900)}

        request = "Crie uma calculadora HTML com soma, subtração e layout responsivo."
        pack.run_pack(
            [{"role": "user", "content": request}],
            self.models(),
            generate=fake_generate,
            think=True,
            think_output_tokens=2048,
            context_window_for_model=context_window,
        )

        expected_models = [pack.MODEL_SPECS[index]["id"] for index in (4, 3, 0, 1, 2)]
        self.assertEqual(selected_models, expected_models)
        self.assertEqual([call["model"] for call in calls], expected_models)
        for call in calls:
            self.assertEqual(call["options"]["num_ctx"], 4096)
            self.assertIn(request, call["messages"][-1]["content"])
            self.assertIn("SUA ETAPA:", call["messages"][-1]["content"])
            self.assertLessEqual(
                chat_context_budget.estimate_prompt_tokens(call["messages"])["estimated_prompt_tokens"]
                + 2048
                + chat_context_budget.DEFAULT_INSTRUCTION_MARGIN_TOKENS,
                4096,
            )

    def test_pipeline_rejects_context_provider_outside_amcs_limits(self):
        def fake_generate(*args, **kwargs):
            raise AssertionError("generation must not start with an invalid context")

        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack(
                [{"role": "user", "content": "Crie uma calculadora."}],
                self.models(),
                generate=fake_generate,
                context_window_for_model=lambda _model: 65536,
            )
        self.assertEqual(caught.exception.details["cause"], "development_pack_invalid_safe_context")

    def test_specialist_failure_reports_stage_model_and_original_cause(self):
        def failing_generate(model, messages, **kwargs):
            raise RuntimeError("ollama_http_error: model does not support this request option")

        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack(
                [{"role": "user", "content": "Crie uma calculadora em HTML."}],
                self.models(),
                generate=failing_generate,
            )
        self.assertEqual(caught.exception.code, "development_pack_specialist_failed")
        self.assertEqual(caught.exception.details["step"], 1)
        self.assertEqual(caught.exception.details["model"], pack.MODEL_SPECS[4]["id"])
        self.assertEqual(caught.exception.details["specialist"], pack.MODEL_SPECS[4]["label"])
        self.assertIn("ollama_http_error", caught.exception.details["cause"])
        self.assertEqual(caught.exception.details["cause_type"], "RuntimeError")

    def test_missing_model_stops_before_generation(self):
        calls = []
        def fake_generate(*args, **kwargs):
            calls.append(args)
            return {"content": "unexpected"}
        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack([{"role": "user", "content": "Crie."}],
                          self.models()[:-1], generate=fake_generate)
        self.assertEqual(caught.exception.code, "development_pack_models_missing")
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
