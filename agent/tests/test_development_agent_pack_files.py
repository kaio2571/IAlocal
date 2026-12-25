from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import development_agent_pack as pack


class DevelopmentAgentPackFileTests(unittest.TestCase):
    def models(self):
        return [{"name": item["id"], "size_bytes": 1024} for item in pack.MODEL_SPECS]

    @staticmethod
    def valid_html():
        return """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>Calculadora</title>
<style>.app { display: grid; gap: 8px; }</style></head>
<body><main class="app"><output id="display">0</output>
<button id="digit" type="button">1</button></main>
<script>
const display = document.getElementById("display");
document.getElementById("digit").addEventListener("click", () => {
  display.textContent = "1";
});
</script></body></html>"""

    def test_small_calculator_uses_one_html_file_and_schema_on_final_auditor(self):
        calls = []

        def fake_generate(model, messages, **kwargs):
            calls.append({"model": model, "messages": messages, **kwargs})
            if "format_schema" in kwargs:
                return {"content": json.dumps({
                    "summary": "Calculadora pronta.",
                    "files": [{
                        "filename": "calculadora.html",
                        "language": "html",
                        "content": self.valid_html(),
                    }],
                })}
            return {"content": "handoff-" + str(len(calls))}

        result = pack.run_pack_files(
            [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {"status": "passed", "required": True, "browser": "Chromium", "checks": {}, "findings": []},
        )

        self.assertEqual(len(calls), 5)
        self.assertNotIn("format_schema", calls[0])
        self.assertIn("format_schema", calls[-1])
        self.assertEqual(calls[-1]["options"]["num_predict"], 2048)
        self.assertEqual(
            calls[-1]["format_schema"]["properties"]["files"]["items"]["properties"]["filename"]["enum"],
            ["index.html"],
        )
        self.assertEqual(result["file_count"], 1)
        self.assertTrue(result["single_file"])
        self.assertTrue(result["single_html"])
        self.assertEqual(result["files"][0]["filename"], "index.html")
        self.assertEqual(result["validation"]["status"], "passed")

    def test_tic_tac_toe_request_adds_deterministic_browser_contract_to_team(self):
        calls = []

        def fake_generate(model, messages, **kwargs):
            calls.append({"model": model, "messages": messages, **kwargs})
            if "format_schema" in kwargs:
                return {"content": json.dumps({
                    "summary": "Jogo da velha pronto.",
                    "files": [{
                        "filename": "index.html",
                        "language": "html",
                        "content": self.valid_html(),
                    }],
                })}
            return {"content": "handoff"}

        pack.run_pack_files(
            [{"role": "user", "content": "Me faça um jogo da velha em HTML."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {
                "status": "passed", "required": True, "browser": "Chromium",
                "checks": {}, "findings": [],
            },
        )

        self.assertEqual(len(calls), 5)
        for call in calls:
            prompt = "\n".join(
                str(item.get("content") or "")
                for item in call["messages"]
                if isinstance(item, dict)
            )
            self.assertIn("data-cell", prompt)
            self.assertIn("data-game-state", prompt)
            self.assertIn("data-game-status", prompt)
            self.assertIn("data-game-reset", prompt)

    def test_explicit_single_python_file_keeps_python_format(self):
        calls = []

        def fake_generate(model, messages, **kwargs):
            calls.append(kwargs)
            if "format_schema" in kwargs:
                properties = kwargs["format_schema"]["properties"]["files"]
                self.assertEqual(properties["maxItems"], 1)
                self.assertNotIn("enum", properties["items"]["properties"]["filename"])
                return {"content": json.dumps({
                    "summary": "Script pronto.",
                    "files": [{
                        "filename": "utilitario.py",
                        "language": "python",
                        "content": "def add(a, b):\n    return a + b\n",
                    }],
                })}
            return {"content": "handoff"}

        result = pack.run_pack_files(
            [{"role": "user", "content": "Crie um único arquivo Python utilitario.py."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {
                "status": "not_required", "required": False, "checks": {}, "findings": []
            },
        )
        self.assertEqual(result["file_count"], 1)
        self.assertEqual(result["files"][0]["filename"], "utilitario.py")
        self.assertEqual(result["files"][0]["language"], "python")
        self.assertFalse(result["single_html"])
        self.assertTrue(result["single_file"])
        self.assertEqual(result["validation"]["status"], "passed")

    def test_explicit_multi_file_request_is_not_forced_into_single_html(self):
        calls = []

        def fake_generate(model, messages, **kwargs):
            calls.append(kwargs)
            if "format_schema" in kwargs:
                self.assertEqual(kwargs["format_schema"]["properties"]["files"]["maxItems"], 12)
                return {"content": json.dumps({
                    "summary": "Projeto.",
                    "files": [
                        {"filename": "index.html", "language": "html", "content":
                         '<!doctype html><html><head><link rel="stylesheet" href="style.css"></head><body><script src="app.js"></script></body></html>'},
                        {"filename": "style.css", "language": "css", "content": "body { margin: 0; }"},
                        {"filename": "app.js", "language": "javascript", "content": "document.body.dataset.ready = '1';"},
                    ],
                })}
            return {"content": "handoff"}

        result = pack.run_pack_files(
            [{"role": "user", "content": "Crie uma calculadora HTML com arquivos separados index.html, style.css e app.js."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {"status": "passed", "required": True, "browser": "Chromium", "checks": {}, "findings": []},
        )
        self.assertFalse(result["single_file"])
        self.assertFalse(result["single_html"])
        self.assertEqual(result["file_count"], 3)
        self.assertEqual(result["validation"]["status"], "passed")

    def test_final_auditor_repairs_invalid_bundle_once_before_delivery(self):
        final_calls = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal final_calls
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            final_calls += 1
            if final_calls == 1:
                return {"content": json.dumps({
                    "summary": "Fragmento.",
                    "files": [{"filename": "index.html", "language": "html", "content":
                               '<div class="calculator">fragment only</div>'}],
                })}
            return {"content": json.dumps({
                "summary": "Corrigido.",
                "files": [{"filename": "index.html", "language": "html", "content": self.valid_html()}],
            })}

        result = pack.run_pack_files(
            [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {"status": "passed", "required": True, "browser": "Chromium", "checks": {}, "findings": []},
        )
        self.assertEqual(final_calls, 2)
        self.assertTrue(result["repair_attempted"])
        self.assertEqual(result["validation"]["status"], "passed")

    def test_runtime_failure_is_repaired_then_blocks_if_it_persists(self):
        final_calls = 0
        runtime_calls = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal final_calls
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            final_calls += 1
            return {"content": json.dumps({
                "summary": "Calculadora.",
                "files": [{"filename": "index.html", "language": "html", "content": self.valid_html()}],
            })}

        def fake_runtime(files, *, messages):
            nonlocal runtime_calls
            runtime_calls += 1
            finding = (
                "calculator_addition_failed"
                if runtime_calls == 1 else "calculator_division_by_zero_unsafe"
            )
            return {
                "status": "failed",
                "required": True,
                "checks": {"calculator_" + str(runtime_calls): "failed"},
                "findings": [{"severity": "error", "code": finding}],
            }

        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack_files(
                [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
                self.models(),
                generate=fake_generate,
                gpu_snapshot_provider=lambda: {"detected": False},
                runtime_verifier=fake_runtime,
            )
        self.assertEqual(final_calls, 2)
        self.assertEqual(runtime_calls, 2)
        self.assertEqual(caught.exception.code, "development_pack_artifact_validation_failed")
        self.assertIn(
            "artifact_browser_verification_failed",
            {item["code"] for item in caught.exception.details["validation"]["findings"]},
        )
        self.assertEqual(
            caught.exception.details["validation"]["runtime"]["findings"][0]["code"],
            "calculator_addition_failed",
        )
        self.assertEqual(
            caught.exception.details["repair_validation"]["runtime"]["findings"][0]["code"],
            "calculator_division_by_zero_unsafe",
        )

    def test_missing_browser_verifier_blocks_before_any_repair(self):
        final_calls = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal final_calls
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            final_calls += 1
            return {"content": json.dumps({
                "summary": "Calculadora.",
                "files": [{"filename": "index.html", "language": "html", "content": self.valid_html()}],
            })}

        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack_files(
                [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
                self.models(),
                generate=fake_generate,
                gpu_snapshot_provider=lambda: {"detected": False},
                runtime_verifier=lambda files, messages=None: {
                    "status": "unavailable",
                    "required": True,
                    "findings": [{"severity": "error", "code": "browser_verifier_unavailable"}],
                },
            )
        self.assertEqual(final_calls, 1)
        self.assertEqual(caught.exception.code, "development_pack_browser_verifier_unavailable")

    def test_malformed_structured_output_is_repaired_once(self):
        final_calls = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal final_calls
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            final_calls += 1
            if final_calls == 1:
                return {"content": "{invalid-json"}
            return {"content": json.dumps({
                "summary": "Corrigido.",
                "files": [{
                    "filename": "index.html",
                    "language": "html",
                    "content": self.valid_html(),
                }],
            })}

        result = pack.run_pack_files(
            [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {
                "status": "passed",
                "required": True,
                "browser": "Chromium",
                "checks": {"calculator_addition_7_plus_8": "passed"},
                "findings": [],
            },
        )
        self.assertEqual(final_calls, 2)
        self.assertTrue(result["repair_attempted"])
        self.assertEqual(result["validation"]["status"], "passed")

    def test_invalid_single_file_count_is_repaired_before_delivery(self):
        final_calls = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal final_calls
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            final_calls += 1
            if final_calls == 1:
                return {"content": json.dumps({
                    "summary": "Pacote errado.",
                    "files": [
                        {"filename": "index.html", "language": "html", "content": self.valid_html()},
                        {"filename": "extra.txt", "language": "text", "content": "unexpected"},
                    ],
                })}
            return {"content": json.dumps({
                "summary": "Corrigido.",
                "files": [{
                    "filename": "index.html",
                    "language": "html",
                    "content": self.valid_html(),
                }],
            })}

        result = pack.run_pack_files(
            [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
            self.models(),
            generate=fake_generate,
            gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {
                "status": "passed",
                "required": True,
                "browser": "Chromium",
                "checks": {},
                "findings": [],
            },
        )
        self.assertEqual(final_calls, 2)
        self.assertTrue(result["repair_attempted"])
        self.assertEqual(result["file_count"], 1)
        self.assertEqual(result["files"][0]["filename"], "index.html")
        self.assertEqual(result["validation"]["status"], "passed")

    def test_malformed_repair_response_is_blocked(self):
        final_calls = 0

        def fake_generate(model, messages, **kwargs):
            nonlocal final_calls
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            final_calls += 1
            return {"content": "{still-not-json"}

        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack_files(
                [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
                self.models(),
                generate=fake_generate,
                gpu_snapshot_provider=lambda: {"detected": False},
                runtime_verifier=lambda files, messages=None: {
                    "status": "passed", "required": True, "checks": {}, "findings": []
                },
            )
        self.assertEqual(final_calls, 2)
        self.assertEqual(caught.exception.code, "development_pack_artifact_validation_failed")
        self.assertTrue(caught.exception.details["repair_attempted"])
        self.assertIn(
            "artifact_output_contract_invalid",
            {item["code"] for item in caught.exception.details["validation"]["findings"]},
        )

    def test_invalid_bundle_is_not_delivered_after_failed_repair(self):
        def fake_generate(model, messages, **kwargs):
            if "format_schema" not in kwargs:
                return {"content": "handoff"}
            return {"content": json.dumps({
                "summary": "Fragmento.",
                "files": [{"filename": "index.html", "language": "html", "content": "<div>no document</div>"}],
            })}

        with self.assertRaises(pack.DevelopmentAgentPackError) as caught:
            pack.run_pack_files(
                [{"role": "user", "content": "Crie uma calculadora simples em HTML."}],
                self.models(),
                generate=fake_generate,
                gpu_snapshot_provider=lambda: {"detected": False},
            runtime_verifier=lambda files, messages=None: {"status": "passed", "required": True, "browser": "Chromium", "checks": {}, "findings": []},
            )
        self.assertEqual(caught.exception.code, "development_pack_artifact_validation_failed")
        self.assertEqual(caught.exception.details["validation"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
