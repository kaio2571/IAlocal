#!/usr/bin/env python3
"""Real Chromium acceptance for generated interactive HTML artifact release gates."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
import artifact_runtime_verifier


CALCULATOR_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Calculadora de teste</title>
  <style>
    body { font: 16px sans-serif; margin: 24px; }
    .calculator { display: grid; grid-template-columns: repeat(4, 56px); gap: 8px; }
    output { grid-column: 1 / -1; min-height: 36px; padding: 8px; border: 1px solid #888; }
    button { min-height: 42px; }
  </style>
</head>
<body>
  <main class="calculator" aria-label="Calculadora">
    <output id="display" aria-live="polite">0</output>
    <button type="button" data-key="7">7</button>
    <button type="button" data-key="8">8</button>
    <button type="button" data-key="0">0</button>
    <button type="button" data-key="9">9</button>
    <button type="button" data-key="4">4</button>
    <button type="button" data-key="6">6</button>
    <button type="button" data-key="2">2</button>
    <button type="button" data-key="+">+</button>
    <button type="button" data-key="-">-</button>
    <button type="button" data-key="*">×</button>
    <button type="button" data-key="/">/</button>
    <button type="button" data-key="=">=</button>
    <button type="button" data-key="clear">C</button>
  </main>
  <script>
    const display = document.getElementById("display");
    let stored = null;
    let operator = null;
    let replaceDisplay = true;

    function digit(value) {
      display.textContent = replaceDisplay || display.textContent === "0"
        ? value : display.textContent + value;
      replaceDisplay = false;
    }
    function choose(value) {
      stored = Number(display.textContent);
      operator = value;
      replaceDisplay = true;
    }
    function calculate() {
      const current = Number(display.textContent);
      if (operator === "/" && current === 0) {
        display.textContent = "Erro";
      } else if (operator === "+") {
        display.textContent = String(stored + current);
      } else if (operator === "-") {
        display.textContent = String(stored - current);
      } else if (operator === "*") {
        display.textContent = String(stored * current);
      } else if (operator === "/") {
        display.textContent = String(stored / current);
      }
      stored = null;
      operator = null;
      replaceDisplay = true;
    }
    function clearAll() {
      display.textContent = "0";
      stored = null;
      operator = null;
      replaceDisplay = true;
    }
    document.querySelectorAll("button").forEach(button => {
      button.addEventListener("click", () => {
        const key = button.dataset.key;
        if (/^[0-9]$/.test(key)) digit(key);
        else if (key === "+" || key === "-" || key === "*" || key === "/") choose(key);
        else if (key === "=") calculate();
        else if (key === "clear") clearAll();
      });
    });
  </script>
</body>
</html>"""


def main() -> int:
    messages = [{
        "role": "user",
        "content": "Crie uma calculadora em HTML com soma e divisão por zero.",
    }]
    valid = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": CALCULATOR_HTML}],
        messages=messages,
        timeout_seconds=25,
    )
    if valid.get("status") != "passed":
        print("VALID CALCULATOR FAILED:")
        print(json.dumps(valid, ensure_ascii=False, indent=2))
        return 1
    required_checks = {
        "document_loaded",
        "visible_content",
        "calculator_addition_7_plus_8",
        "calculator_subtraction_9_minus_4",
        "calculator_multiplication_6_times_7",
        "calculator_division_8_by_2",
        "calculator_division_by_zero",
    }
    missing = required_checks.difference((valid.get("checks") or {}).keys())
    if missing:
        print("MISSING BROWSER CHECKS:", sorted(missing))
        print(json.dumps(valid, ensure_ascii=False, indent=2))
        return 1

    broken = CALCULATOR_HTML.replace(
        "display.textContent = String(stored + current);",
        "display.textContent = String(stored + current + 1);",
    )
    invalid = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": broken}],
        messages=messages,
        timeout_seconds=25,
    )
    if invalid.get("status") != "failed":
        print("BROKEN CALCULATOR WAS NOT REJECTED:")
        print(json.dumps(invalid, ensure_ascii=False, indent=2))
        return 1
    if "calculator_addition_7_plus_8_failed" not in {
        item.get("code") for item in invalid.get("findings", [])
    }:
        print("BROWSER DID NOT REPORT THE EXPECTED CALCULATOR FAILURE:")
        print(json.dumps(invalid, ensure_ascii=False, indent=2))
        return 1

    print("Generated artifact Chromium acceptance passed: valid calculator accepted; broken addition rejected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
