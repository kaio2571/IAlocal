import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ialocal_agent as agent


class FakeResponse:
    status = 200

    def __init__(self, body=b"{}"):
        self.body = body
        self.closed = False

    def read(self, _limit=-1):
        return self.body

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class ManagedVoiceRuntimeTokenTests(unittest.TestCase):
    def test_token_is_saved_with_real_newline_and_runtime_is_reused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "AI"
            runtime_root = root / "Environments" / "TTS" / "runtimes" / "piper-test"
            runtime_python = runtime_root / "bin" / "python"
            runtime_python.parent.mkdir(parents=True)
            runtime_python.write_text("#!/bin/sh\n", encoding="utf-8")
            model_dir = root / "Models" / "Downloads" / "TTS" / "piper-cadu-medium"
            model_dir.mkdir(parents=True)
            model = model_dir / "voice.onnx"
            config = model_dir / "voice.onnx.json"
            model.write_bytes(b"model")
            config.write_text("{}", encoding="utf-8")
            active_path = root / "Executors" / "TTS" / "active.json"
            active_path.parent.mkdir(parents=True)
            active_path.write_text(json.dumps({
                "engine": "piper",
                "model_id": "piper-cadu-medium",
                "runtime_path": str(runtime_root),
                "runtime_python": str(runtime_python),
                "model_path": str(model),
                "config_path": str(config),
            }), encoding="utf-8")

            process = mock.MagicMock()
            process.poll.return_value = None
            launched = {}
            popen_calls = []

            def fake_popen(command, **_kwargs):
                popen_calls.append(command)
                launched["token"] = command[command.index("--token") + 1]
                return process

            def fake_urlopen(request, timeout=None):
                supplied = next(
                    (value for name, value in request.header_items() if name.lower() == "x-ialocal-voice-token"),
                    "",
                )
                if request.full_url.endswith("/health"):
                    if "token" not in launched:
                        raise urllib.error.URLError("runtime is not running yet")
                    if supplied != launched["token"]:
                        raise urllib.error.HTTPError(request.full_url, 403, "forbidden", {}, None)
                    return FakeResponse(json.dumps({
                        "status": "ok", "model_id": "piper-cadu-medium"
                    }).encode("utf-8"))
                if supplied != launched.get("token"):
                    raise urllib.error.HTTPError(request.full_url, 403, "forbidden", {}, None)
                return FakeResponse(b'{"type":"audio"}\n')

            previous_process = agent._VOICE_RUNTIME_PROCESS
            previous_model_id = agent._VOICE_RUNTIME_MODEL_ID
            agent._VOICE_RUNTIME_PROCESS = None
            agent._VOICE_RUNTIME_MODEL_ID = ""
            try:
                with mock.patch.object(agent.subprocess, "Popen", side_effect=fake_popen), \
                     mock.patch.object(agent.urllib.request, "urlopen", side_effect=fake_urlopen):
                    first = agent._voice_runtime_upstream(root, "Olá")
                    first.close()
                    token_file = root / "Agents" / "ialocal-agent" / "config" / "voice-runtime.token"
                    stored = token_file.read_text(encoding="ascii")
                    second = agent._voice_runtime_upstream(root, "Tudo bem?")
                    second.close()
            finally:
                agent._VOICE_RUNTIME_PROCESS = previous_process
                agent._VOICE_RUNTIME_MODEL_ID = previous_model_id

            self.assertEqual(len(popen_calls), 1, "a second speech request must reuse the running runtime")
            self.assertTrue(stored.endswith("\n"), "token file must end with an actual newline")
            self.assertNotIn("\\n", stored, "token file must not contain a literal backslash-n sequence")
            self.assertEqual(stored.strip(), launched["token"])


if __name__ == "__main__":
    unittest.main()
