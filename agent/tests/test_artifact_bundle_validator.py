from __future__ import annotations

import json
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import artifact_validator


class ArtifactBundleValidatorTests(unittest.TestCase):
    def user_sample(self):
        return [
            {
                "filename": "index.html",
                "language": "html",
                "content": """<!-- Adicionar os botões operadores com IDs corretos -->
<div class="buttons">
  <button id="btn-clear">C</button>
  <button id="btn-delete">DEL</button>
  <button id="btn-divide">÷</button>
  <button id="btn-multiply">×</button>
  <!-- ... outros botões com IDs #btn-plus, #btn-minus, #btn-0 a #btn-9 -->
</div>""",
            },
            {
                "filename": "granite.js",
                "language": "javascript",
                "content": """// Validação de divisão por zero
if (currentOperand === '0' && operator === '/') {
  display.textContent = 'Error';
  return;
}

// Limitar ponto decimal
if (event.target.id === 'btn-decimal' && display.textContent.includes('.')) return;""",
            },
            {
                "filename": "style.css",
                "language": "css",
                "content": """/* Adicionar margem e alinhamento para melhor responsividade */
.calculator-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}""",
            },
        ]

    def test_optional_html_validate_is_skipped_when_not_installed(self):
        with mock.patch.object(artifact_validator.shutil, "which", return_value=None):
            result = artifact_validator._html5_external_check(
                "<!doctype html><html><head></head><body>ok</body></html>"
            )
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "html_validate_unavailable")

    def test_html_validate_reports_actionable_offline_findings(self):
        report = [{
            "filePath": "index.html",
            "messages": [{
                "ruleId": "close-order",
                "severity": 2,
                "line": 32,
                "column": 7,
                "message": "Unexpected close-tag",
            }],
        }]
        completed = mock.Mock(returncode=1, stdout=json.dumps(report), stderr="")
        with mock.patch.object(artifact_validator.shutil, "which", return_value="/usr/bin/html-validate"), \\
             mock.patch.object(artifact_validator.subprocess, "run", return_value=completed) as run:
            result = artifact_validator._html5_external_check(
                "<!doctype html><html><head></head><body><div></body></html>"
            )
        self.assertEqual(result["status"], "failed")
        self.assertIn("32:7", result["detail"])
        self.assertIn("close-order", result["detail"])
        self.assertIn("Unexpected close-tag", result["detail"])
        self.assertEqual(run.call_args.args[0][1:3], ["--formatter", "json"])

    def test_html_validate_accepts_a_clean_offline_report(self):
        completed = mock.Mock(returncode=0, stdout="[]", stderr="")
        with mock.patch.object(artifact_validator.shutil, "which", return_value="/usr/bin/html-validate"), \\
             mock.patch.object(artifact_validator.subprocess, "run", return_value=completed):
            result = artifact_validator._html5_external_check(
                "<!doctype html><html><head></head><body>ok</body></html>"
            )
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["engine"], "html-validate")

    def test_rejects_the_uploaded_incomplete_calculator_fragments(self):
        report = artifact_validator.validate_artifact_bundle(self.user_sample())
        self.assertEqual(report["status"], "failed")
        codes = {item["code"] for item in report["findings"]}
        self.assertIn("artifact_placeholder_or_instruction", codes)
        self.assertIn("html_document_incomplete", codes)
        self.assertIn("javascript_syntax_error", codes)
        self.assertIn("bundle_javascript_not_linked", codes)
        self.assertIn("bundle_stylesheet_not_linked", codes)

    def test_rejects_the_exact_three_uploaded_calculator_fragments(self):
        files = [
            {
                "filename": "index.html",
                "language": "html",
                "content": """<!-- Adicionar botões faltantes -->
<div class="buttons">
  <button class="btn btn-number">7</button>
  <button class="btn btn-number">8</button>
  <button class="btn btn-number">9</button>
  <button class="btn btn-operator">/</button>
  <!-- ... outros botões (0-6, *, -, +, =, clear, backspace) -->
</div>""",
            },
            {
                "filename": "estilo.css",
                "language": "css",
                "content": """/* Adicionar responsividade */
@media (max-width: 480px) {
  .buttons {
    flex-direction: column;
  }
  .btn {
    width: 100%;
  }
}""",
            },
            {
                "filename": "script.js",
                "language": "javascript",
                "content": """// Exemplo de validação de divisão por zero
function calcular() {
  const display = document.getElementById('display');
  const valor = parseFloat(display.textContent);
  if (isNaN(valor) || valor === 0) return; // Evitar divisão por zero
  // Lógica de cálculo...
}

// Tratar expressões inválidas (ex: ++, /0)
function validarExpressao(expressao) {
  const invalidos = /(\\+{2,})|(\\*{2,})|(\\/0)/.test(expressao);
  if (invalidos) {
    display.textContent = 'Erro';
  }
}""",
            },
        ]
        report = artifact_validator.validate_artifact_bundle(files, require_single_html=True)
        self.assertEqual(report["status"], "failed")
        codes = {item["code"] for item in report["findings"]}
        self.assertIn("single_html_contract_violated", codes)
        self.assertIn("artifact_placeholder_or_instruction", codes)
        self.assertIn("html_document_incomplete", codes)
        self.assertIn("bundle_javascript_not_linked", codes)
        self.assertIn("bundle_stylesheet_not_linked", codes)
        self.assertFalse(artifact_validator.artifact_validation_is_acceptable(report))

    def test_single_html_contract_requires_exact_index_html(self):
        html = "<!doctype html><html><head><title>x</title></head><body><main>ok</main></body></html>"
        valid = artifact_validator.validate_artifact_bundle([
            {"filename": "index.html", "language": "html", "content": html}
        ], require_single_html=True)
        self.assertTrue(artifact_validator.artifact_validation_is_acceptable(valid), valid["findings"])
        wrong_name = artifact_validator.validate_artifact_bundle([
            {"filename": "calculator.html", "language": "html", "content": html}
        ], require_single_html=True)
        self.assertFalse(artifact_validator.artifact_validation_is_acceptable(wrong_name))
        too_many = artifact_validator.validate_artifact_bundle([
            {"filename": "index.html", "language": "html", "content": html},
            {"filename": "extra.txt", "language": "text", "content": "extra"},
        ], require_single_html=True)
        self.assertFalse(artifact_validator.artifact_validation_is_acceptable(too_many))

    def test_single_html_intent_is_shared_across_portuguese_requests(self):
        self.assertTrue(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "faca uma calculadora em html"}
        ]))
        self.assertFalse(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "crie calculadora html com tres arquivos separados"}
        ]))
        self.assertTrue(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "gere um unico arquivo HTML para uma ferramenta"}
        ]))
        self.assertTrue(artifact_validator.single_file_output_requested([
            {"role": "user", "content": "Crie um único arquivo Python utilitario.py."}
        ]))
        self.assertFalse(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "Crie um único arquivo Python utilitario.py."}
        ]))
        self.assertFalse(artifact_validator.single_file_output_requested([
            {"role": "user", "content": "Crie três arquivos separados: index.html, style.css e app.js."}
        ]))
        self.assertTrue(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "Create one HTML file"}
        ]))

    def test_accepts_a_complete_self_contained_html_bundle(self):
        html = """<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Calculadora</title>
  <style>
    body { margin: 0; font-family: sans-serif; }
    .calculator { display: grid; gap: 8px; }
  </style>
</head>
<body>
  <main class="calculator">
    <output id="display">0</output>
    <button id="digit-one" type="button">1</button>
  </main>
  <script>
    const display = document.getElementById("display");
    document.getElementById("digit-one").addEventListener("click", () => {
      display.textContent = "1";
    });
  </script>
</body>
</html>"""
        report = artifact_validator.validate_artifact_bundle([
            {"filename": "index.html", "language": "html", "content": html}
        ])
        self.assertEqual(report["status"], "passed", report["findings"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["checks"]["html_documents"], 1)

    def test_rejects_missing_javascript_dom_ids(self):
        html = """<!doctype html><html><head><title>x</title></head><body>
<button id="btn-clear">C</button>
<script src="app.js"></script>
</body></html>"""
        js = 'document.getElementById("btn-plus").addEventListener("click", () => {});'
        report = artifact_validator.validate_artifact_bundle([
            {"filename": "index.html", "language": "html", "content": html},
            {"filename": "app.js", "language": "javascript", "content": js},
        ])
        self.assertEqual(report["status"], "failed")
        self.assertIn("javascript_dom_id_missing", {x["code"] for x in report["findings"]})

    def test_accepts_linked_multi_file_bundle_with_consistent_contracts(self):
        html = """<!doctype html><html><head><title>x</title>
<link rel="stylesheet" href="style.css"></head><body>
<main class="app"><button id="run">Run</button></main>
<script src="app.js"></script></body></html>"""
        css = ".app { display: grid; gap: 8px; }"
        js = 'document.getElementById("run").addEventListener("click", () => {});'
        report = artifact_validator.validate_artifact_bundle([
            {"filename": "index.html", "language": "html", "content": html},
            {"filename": "style.css", "language": "css", "content": css},
            {"filename": "app.js", "language": "javascript", "content": js},
        ])
        self.assertEqual(report["status"], "passed", report["findings"])

    def test_commonjs_files_keep_commonjs_top_level_return_semantics(self):
        report = artifact_validator.validate_artifact_bundle([
            {
                "filename": "legacy.cjs",
                "language": "cjs",
                "content": "return; module.exports = { ready: true };",
            }
        ])
        self.assertEqual(report["status"], "passed", report["findings"])

    def test_rejects_invalid_css_blocks(self):
        report = artifact_validator.validate_artifact_bundle([
            {"filename": "style.css", "language": "css", "content": ".app { display: grid;"}
        ])
        self.assertEqual(report["status"], "failed")
        self.assertIn("css_syntax_or_structure_invalid", {x["code"] for x in report["findings"]})

    def test_rejects_unlinked_or_missing_local_dependencies(self):
        html = """<!doctype html><html><head><title>x</title>
<link rel="stylesheet" href="missing.css"></head><body><main></main></body></html>"""
        report = artifact_validator.validate_artifact_bundle([
            {"filename": "index.html", "language": "html", "content": html}
        ])
        self.assertEqual(report["status"], "failed")
        self.assertIn("bundle_dependency_missing", {x["code"] for x in report["findings"]})


class ArtifactRepairFeedbackTests(unittest.TestCase):
    def test_feedback_combines_static_runtime_and_per_file_errors_without_source_code(self):
        report = {
            "status": "failed",
            "findings": [
                {"severity": "error", "code": "html_document_incomplete", "detail": "missing body"},
                {"severity": "warning", "code": "style_warning", "detail": "ignored"},
            ],
            "runtime": {
                "status": "failed",
                "findings": [
                    {"severity": "error", "code": "calculator_division_by_zero_unsafe",
                     "detail": "did not display explicit error"},
                ],
            },
            "files": [{
                "filename": "index.html",
                "findings": [
                    {"severity": "error", "code": "javascript_syntax_error", "detail": "unexpected token"},
                ],
            }],
            "checks": {"html": "failed", "css": "passed", "runtime": False},
        }
        feedback = artifact_validator.build_artifact_repair_feedback(
            "chat_artifact_release_gate_failed", {"validation": report}
        )
        codes = {item["code"] for item in feedback["findings"]}
        self.assertEqual(
            codes,
            {"html_document_incomplete", "calculator_division_by_zero_unsafe", "javascript_syntax_error"},
        )
        self.assertEqual(set(feedback["failed_checks"]), {"html", "runtime"})
        self.assertNotIn("generated source", str(feedback).lower())

    def test_repair_feedback_preserves_full_js_parser_diagnostic_and_detects_nested_failures(self):
        detail = (
            "SyntaxError: Identifier 'lastTime' has already been declared. "
            + ("parser-context " * 70)
        )
        report = {
            "files": [{
                "filename": "index.html",
                "findings": [{
                    "severity": "error",
                    "code": "javascript_syntax_error",
                    "detail": detail,
                }],
            }],
        }
        feedback = artifact_validator.build_artifact_repair_feedback(
            "chat_artifact_release_gate_failed", report
        )
        self.assertEqual(len(feedback["findings"][0]["detail"]), 640)
        self.assertIn("lastTime", feedback["findings"][0]["detail"])
        self.assertTrue(artifact_validator.contains_javascript_syntax_error({
            "repair_validation": report,
        }))
        self.assertTrue(artifact_validator.contains_javascript_syntax_error({
            "runtime": {"findings": [{
                "severity": "error",
                "code": "browser_page_exception",
                "detail": "Uncaught SyntaxError: Identifier 'lastTime' has already been declared",
            }]},
        }))
        self.assertFalse(artifact_validator.contains_javascript_syntax_error({
            "runtime": {"findings": [{
                "severity": "error",
                "code": "browser_page_exception",
                "detail": "TypeError: cannot read properties of null",
            }]},
        }))
        self.assertFalse(artifact_validator.contains_javascript_syntax_error({
            "findings": [{"severity": "error", "code": "html_document_incomplete"}],
        }))

    def test_repairability_is_allowlisted_and_bounded(self):
        self.assertTrue(artifact_validator.is_artifact_repairable_error(
            "chat_artifact_release_gate_failed"
        ))
        self.assertTrue(artifact_validator.is_artifact_repairable_error(
            "development_pack_artifact_json_invalid"
        ))
        self.assertFalse(artifact_validator.is_artifact_repairable_error(
            "chat_artifact_browser_verifier_unavailable"
        ))
        self.assertFalse(artifact_validator.is_artifact_repairable_error(
            "ollama_unavailable"
        ))
        feedback = artifact_validator.build_artifact_repair_feedback(
            "ollama_invalid_file_json", None
        )
        self.assertEqual(len(feedback["findings"]), 1)
        self.assertEqual(feedback["findings"][0]["code"], "ollama_invalid_file_json")


if __name__ == "__main__":
    unittest.main()
