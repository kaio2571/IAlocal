import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ialocal_agent as agent


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def read(self, _limit):
        return json.dumps(self.payload).encode("utf-8")


class ChatModelSwitchTests(unittest.TestCase):
    def test_ollama_unload_uses_empty_chat_and_keep_alive_zero_then_verifies(self):
        opener = mock.Mock()
        opener.open.return_value = FakeResponse({"done": True, "done_reason": "unload"})
        with mock.patch.object(agent.urllib.request, "build_opener", return_value=opener), \
             mock.patch.object(agent, "_ollama_running_models", side_effect=[
                 ["qwen3:4b"], [],
             ]):
            agent._unload_ollama_model("qwen3:4b")

        request = opener.open.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(payload["model"], "qwen3:4b")
        self.assertEqual(payload["messages"], [])
        self.assertEqual(payload["keep_alive"], 0)
        self.assertFalse(payload["stream"])

    def test_switch_keeps_target_model_and_unloads_other_ollama_runners(self):
        with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-switch-test"}), \
             mock.patch.object(agent, "_validate_chat_switch_target", return_value=("qwen3:4b", "ollama")), \
             mock.patch.object(agent, "_preflight_nonselected_managed_runtimes", return_value=[("RustingStrata", object())]) as preflight, \
             mock.patch.object(agent, "_stop_nonselected_managed_runtimes", return_value=["RustingStrata"]) as stop, \
             mock.patch.object(agent, "_ollama_running_models", return_value=["qwen3:4b", "qwen3.5:9b"]), \
             mock.patch.object(agent, "_unload_ollama_model") as unload, \
             mock.patch.object(agent, "_chat_kv_cache_policy", return_value={"placement": "backend_managed", "quantization": "q8_0"}):
            result = agent.switch_chat_model_resources("qwen3:4b")

        preflight.assert_called_once()
        stop.assert_called_once()
        unload.assert_called_once_with("qwen3.5:9b")
        self.assertEqual(result["model"], "qwen3:4b")
        self.assertEqual(result["backend"], "ollama")
        self.assertEqual(result["unloaded_ollama_models"], ["qwen3.5:9b"])
        self.assertEqual(result["stopped_runtimes"], ["RustingStrata"])

    def test_external_runtime_preflight_fails_before_any_managed_runtime_is_stopped(self):
        strata = mock.Mock()
        strata.status.return_value = {"server": {"running": True}}
        llama = mock.Mock()
        llama.status.return_value = {
            "server_healthy": True,
            "service_active": True,
            "managed": False,
            "can_stop": False,
        }
        with mock.patch.object(agent.experimental_runtime_manager, "get_manager", return_value=strata), \
             mock.patch.object(agent.llama_cpp_runtime, "LlamaCppRuntimeManager", return_value=llama), \
             mock.patch.object(agent.socket, "create_connection", side_effect=OSError("port not in use")):
            with self.assertRaisesRegex(RuntimeError, "chat_llama_external_runtime_active"):
                agent._preflight_nonselected_managed_runtimes(
                    "ollama", Path("/tmp/ialocal-runtime-preflight-test")
                )

        strata.stop_server.assert_not_called()
        llama.stop.assert_not_called()

    def test_invalid_target_does_not_stop_any_runtime(self):
        with mock.patch.object(agent, "_validate_chat_switch_target", side_effect=ValueError("invalid_chat_model")), \
             mock.patch.object(agent, "_stop_nonselected_managed_runtimes") as stop:
            with self.assertRaisesRegex(ValueError, "invalid_chat_model"):
                agent.switch_chat_model_resources("invalid")
        stop.assert_not_called()


    def test_verified_installed_rustingstrata_is_a_valid_target_before_server_start(self):
        manager = mock.Mock()
        manager.status.return_value = {
            "runtime": {"installed": True},
            "model": {"verified": True, "filename": "Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf"},
            "server": {"running": False},
        }
        with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-strata-offline"}), \
             mock.patch.object(agent.rustingstrata_runtime, "chat_models", return_value=[]), \
             mock.patch.object(agent.experimental_runtime_manager, "get_manager", return_value=manager):
            model = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-Q4_K_M"
            self.assertEqual(agent._validate_chat_switch_target(model), (model, "rustingstrata"))

    def test_unmanaged_listener_blocks_strata_activation_before_resource_release(self):
        strata = mock.Mock()
        strata.status.return_value = {"server": {"running": False}}
        with mock.patch.object(agent.experimental_runtime_manager, "get_manager", return_value=strata), \
             mock.patch.object(agent.socket, "create_connection", return_value=mock.MagicMock()):
            with self.assertRaisesRegex(RuntimeError, "chat_rustingstrata_external_runtime_active"):
                agent._preflight_nonselected_managed_runtimes(
                    "rustingstrata", Path("/tmp/ialocal-runtime-preflight-test")
                )

    def test_strata_activation_starts_server_and_waits_for_exact_api_model(self):
        manager = mock.Mock()
        manager.status.side_effect = [{"server": {"running": False}}, {"server": {"running": True}}]
        selected = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-Q4_K_M"
        with mock.patch.object(agent.rustingstrata_runtime, "chat_models", side_effect=[
            [], [{"name": selected, "ready": True}],
        ]), mock.patch.object(agent.time, "sleep"):
            started, resolved = agent._ensure_rustingstrata_chat_model_ready(
                selected, Path("/tmp/ialocal-strata-start"), manager, timeout=2.0
            )
        self.assertTrue(started)
        self.assertEqual(resolved, selected)
        manager.start_server.assert_called_once_with()

    def test_strata_activation_accepts_single_api_alias_different_from_gguf_stem(self):
        manager = mock.Mock()
        manager.status.return_value = {"server": {"running": True}}
        selected = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-Q4_K_M"
        canonical = "rustingstrata:runtime-qwen3-30b"
        with mock.patch.object(agent.rustingstrata_runtime, "chat_models", return_value=[
            {"name": canonical, "ready": True},
        ]):
            started, resolved = agent._ensure_rustingstrata_chat_model_ready(
                selected, Path("/tmp/ialocal-strata-alias"), manager, timeout=2.0
            )
        self.assertFalse(started)
        self.assertEqual(resolved, canonical)

    def test_switch_starts_strata_only_after_old_resources_are_released(self):
        events = []
        selected = "rustingstrata:Qwen3-30B-A3B-Instruct-2507-Q4_K_M"
        with mock.patch.dict(agent.os.environ, {"IALOCAL_AI_ROOT": "/tmp/ialocal-strata-switch"}), \
             mock.patch.object(agent, "_validate_chat_switch_target", return_value=(selected, "rustingstrata")), \
             mock.patch.object(agent, "_preflight_nonselected_managed_runtimes", return_value=[]), \
             mock.patch.object(agent, "_ollama_running_models", return_value=["qwen3:4b"]), \
             mock.patch.object(agent, "_unload_ollama_model", side_effect=lambda model: events.append("unload:"+model)), \
             mock.patch.object(agent, "_stop_nonselected_managed_runtimes", side_effect=lambda plan: events.append("stop") or []), \
             mock.patch.object(agent, "_ensure_rustingstrata_chat_model_ready", side_effect=lambda *args: events.append("start") or (True, selected)), \
             mock.patch.object(agent, "_chat_kv_cache_policy", return_value={"placement": "executor_managed"}):
            result = agent.switch_chat_model_resources(selected)
        self.assertEqual(events, ["unload:qwen3:4b", "stop", "start"])
        self.assertEqual(result["started_runtimes"], ["RustingStrata"])
        self.assertEqual(result["backend"], "rustingstrata")


if __name__ == "__main__":
    unittest.main(verbosity=2)
