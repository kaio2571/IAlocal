from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import artifact_runtime_verifier as runtime


class ArtifactRuntimeVerifierTests(unittest.TestCase):
    def test_tic_tac_toe_intent_is_recognized_in_portuguese_and_english(self):
        self.assertTrue(runtime.tic_tac_toe_requested([
            {"role": "user", "content": "me faça um jogo da velha em html"}
        ]))
        self.assertTrue(runtime.tic_tac_toe_requested([
            {"role": "user", "content": "Build a tic-tac-toe game"}
        ]))
        self.assertFalse(runtime.tic_tac_toe_requested([
            {"role": "user", "content": "Create a calendar in HTML"}
        ]))

    def test_static_html_does_not_require_browser_runtime(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><head><title>Readme</title></head><body>Olá</body></html>",
        }]
        self.assertFalse(runtime.runtime_verification_required(files))
        report = runtime.verify_artifact_bundle(files)
        self.assertEqual(report["status"], "not_required")
        self.assertFalse(report["required"])

    def test_interactive_html_requires_browser_runtime(self):
        files = [{
            "filename": "index.html",
            "content": (
                "<!doctype html><html><head><title>Tool</title></head>"
                "<body><button id='go'>Run</button><script>document.getElementById('go');</script></body></html>"
            ),
        }]
        self.assertTrue(runtime.runtime_verification_required(files))

    def test_calculator_intent_requires_runtime_even_when_generated_html_has_no_controls(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><head><title>Calculadora</title></head><body><h1>Calculadora</h1></body></html>",
        }]
        messages = [{"role": "user", "content": "me gere uma calculadora em html"}]
        self.assertTrue(runtime.runtime_verification_required(files, messages))
        with mock.patch.object(runtime, "_candidate_python_paths", return_value=[]):
            report = runtime.verify_artifact_bundle(files, messages=messages)
        self.assertEqual(report["status"], "unavailable")
        self.assertTrue(report["required"])

    def test_explanation_about_calculator_does_not_force_browser_runtime(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><head><title>Informação</title></head><body><h1>Como funciona uma calculadora</h1></body></html>",
        }]
        messages = [{"role": "user", "content": "Explique como funciona uma calculadora."}]
        self.assertFalse(runtime.runtime_verification_required(files, messages))

    def test_unavailable_browser_runtime_is_explicit_and_fail_closed(self):
        files = [{
            "filename": "index.html",
            "content": (
                "<!doctype html><html><head><title>Tool</title></head>"
                "<body><button>Run</button></body></html>"
            ),
        }]
        with mock.patch.object(runtime, "_candidate_python_paths", return_value=[]):
            report = runtime.verify_artifact_bundle(files)
        self.assertEqual(report["status"], "unavailable")
        self.assertTrue(report["required"])
        merged = runtime.merge_runtime_report({
            "status": "passed",
            "error_count": 0,
            "warning_count": 0,
            "findings": [],
            "files": [{"filename": "index.html", "status": "passed", "findings": []}],
            "checks": {},
        }, report)
        self.assertEqual(merged["status"], "failed")
        self.assertIn(
            "artifact_browser_verification_unavailable",
            {item["code"] for item in merged["findings"]},
        )

    def test_runtime_failure_becomes_a_blocking_artifact_finding(self):
        static = {
            "status": "passed",
            "error_count": 0,
            "warning_count": 0,
            "findings": [],
            "files": [{"filename": "index.html", "status": "passed", "findings": []}],
            "checks": {},
        }
        merged = runtime.merge_runtime_report(static, {
            "status": "failed",
            "required": True,
            "checks": {"calculator_addition_7_plus_8": "failed"},
            "findings": [{"severity": "error", "code": "calculator_addition_failed"}],
        })
        self.assertEqual(merged["status"], "failed")
        self.assertEqual(merged["error_count"], 1)
        self.assertIn(
            "artifact_browser_verification_failed",
            {item["code"] for item in merged["findings"]},
        )

    def test_interactive_generic_html_requires_real_action_and_assertion_cases(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><body><button id='go'>Run</button></body></html>",
        }]
        report = runtime.verify_artifact_bundle(
            files,
            messages=[{"role": "user", "content": "Create an interactive HTML tool"}],
            require_behavioral_tests=True,
        )
        self.assertEqual(report["status"], "failed")
        self.assertIn(
            "browser_behavioral_tests_missing",
            {item["code"] for item in report["findings"]},
        )

    def test_declarative_browser_cases_are_validated_before_launch(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><body><button id='go'>Run</button></body></html>",
        }]
        cases = [
            {
                "name": "button updates result",
                "steps": [
                    {"action": "click", "selector": "#go"},
                    {"action": "expect_text", "selector": "#result", "expected": "Done"},
                ],
            },
            {
                "name": "result remains visible",
                "steps": [
                    {"action": "click", "selector": "#go"},
                    {"action": "expect_visible", "selector": "#result"},
                ],
            },
        ]
        with mock.patch.object(runtime, "_candidate_python_paths", return_value=[]):
            report = runtime.verify_artifact_bundle(
                files,
                messages=[{"role": "user", "content": "Create an interactive HTML tool"}],
                test_cases=cases,
                require_behavioral_tests=True,
            )
        self.assertEqual(report["status"], "unavailable")
        self.assertEqual(report["test_case_count"], 2)
        self.assertNotIn(
            "browser_behavioral_tests_missing",
            {item["code"] for item in report["findings"]},
        )

    def test_generic_interactive_html_rejects_single_test_case(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><body><button id='go'>Run</button><output id='result'>0</output></body></html>",
        }]
        report = runtime.verify_artifact_bundle(
            files,
            messages=[{"role": "user", "content": "Create an interactive HTML tool"}],
            test_cases=[{
                "name": "one click",
                "steps": [
                    {"action": "click", "selector": "#go"},
                    {"action": "expect_text", "selector": "#result", "expected": "1"},
                ],
            }],
            require_behavioral_tests=True,
        )
        self.assertEqual(report["status"], "failed")
        self.assertIn(
            "browser_behavioral_test_case_count_invalid",
            {item["code"] for item in report["findings"]},
        )

    def test_declarative_browser_tests_reject_arbitrary_code_actions(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><body><button id='go'>Run</button></body></html>",
        }]
        report = runtime.verify_artifact_bundle(
            files,
            test_cases=[{
                "name": "unsafe script",
                "steps": [
                    {"action": "evaluate", "selector": "body", "value": "fetch('https://example.invalid')"},
                    {"action": "expect_text", "selector": "body", "expected": "Done"},
                ],
            }],
            require_behavioral_tests=True,
        )
        self.assertEqual(report["status"], "failed")
        self.assertIn(
            "browser_probe_invalid_test_step",
            {item["code"] for item in report["findings"]},
        )

    def test_behavioral_test_case_requires_a_real_action_and_assertion(self):
        files = [{
            "filename": "index.html",
            "content": "<!doctype html><html><body><button id='go'>Run</button></body></html>",
        }]
        report = runtime.verify_artifact_bundle(
            files,
            test_cases=[{
                "name": "assertion only",
                "steps": [{"action": "expect_visible", "selector": "#go"}],
            }],
            require_behavioral_tests=True,
        )
        self.assertEqual(report["status"], "failed")
        self.assertIn(
            "browser_probe_test_case_requires_action_and_assertion",
            {item["code"] for item in report["findings"]},
        )

    def test_probe_rejects_unsafe_filenames(self):
        files = [{
            "filename": "../escape.html",
            "content": "<!doctype html><html><head></head><body><button>Run</button></body></html>",
        }]
        report = runtime.verify_artifact_bundle(
            files, messages=[{"role": "user", "content": "create an interactive html tool"}]
        )
        self.assertEqual(report["status"], "failed")
        self.assertIn(
            "browser_probe_invalid_file",
            {item["code"] for item in report["findings"]},
        )


if __name__ == "__main__":
    unittest.main()
