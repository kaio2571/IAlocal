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



BROKEN_STATE_CALCULATOR_HTML = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Calculator regression</title></head>
<body>
  <div id="display">0</div>
  <button onclick="calculator.clear()">AC</button>
  <button onclick="calculator.appendNumber(7)">7</button>
  <button onclick="calculator.appendNumber(8)">8</button>
  <button onclick="calculator.appendNumber(9)">9</button>
  <button onclick="calculator.appendNumber(6)">6</button>
  <button onclick="calculator.appendNumber(4)">4</button>
  <button onclick="calculator.appendNumber(2)">2</button>
  <button onclick="calculator.appendNumber(0)">0</button>
  <button onclick="calculator.appendOperator('+')">+</button>
  <button onclick="calculator.appendOperator('-')">-</button>
  <button onclick="calculator.appendOperator('*')">×</button>
  <button onclick="calculator.appendOperator('/')">÷</button>
  <button onclick="calculator.calculate()">=</button>
  <script>
    class Calculator {
      constructor() {
        this.displayElement = document.getElementById("display");
        this.currentValue = "0";
        this.previousValue = null;
        this.operator = null;
        this.wasOperationPerformed = false;
      }
      updateDisplay() {
        this.displayElement.textContent = parseFloat(this.currentValue).toLocaleString("pt-BR");
      }
      appendNumber(number) {
        if (this.currentValue === "0" || this.currentValue === "Error") {
          this.currentValue = number.toString();
        } else {
          this.currentValue += number.toString();
        }
        this.updateDisplay();
      }
      appendOperator(operator) {
        this.previousValue = this.currentValue;
        this.operator = operator;
        this.wasOperationPerformed = true;
      }
      calculate() {
        if (this.operator === null || this.previousValue === null) return;
        const prev = parseFloat(this.previousValue);
        const current = parseFloat(this.currentValue);
        let result;
        if (this.operator === "+") result = prev + current;
        else if (this.operator === "-") result = prev - current;
        else if (this.operator === "*") result = prev * current;
        else if (this.operator === "/") {
          if (current === 0) {
            this.currentValue = "Erro: Divisão por zero";
            this.updateDisplay();
            return;
          }
          result = prev / current;
        }
        this.currentValue = String(result);
        this.previousValue = null;
        this.operator = null;
        this.wasOperationPerformed = false;
        this.updateDisplay();
      }
      clear() {
        this.currentValue = "0";
        this.previousValue = null;
        this.operator = null;
        this.wasOperationPerformed = false;
        this.updateDisplay();
      }
    }
    const calculator = new Calculator();
  </script>
</body>
</html>"""


CLICK_COUNTER_HTML = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Contador</title></head>
<body>
  <main>
    <output id="count" aria-live="polite">0</output>
    <button id="increment" type="button">Incrementar</button>
  </main>
  <script>
    let count = 0;
    document.getElementById("increment").addEventListener("click", () => {
      count += 1;
      document.getElementById("count").textContent = String(count);
    });
  </script>
</body>
</html>"""


TIC_TAC_TOE_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Jogo da velha de teste</title>
  <style>
    body { font: 16px sans-serif; margin: 24px; }
    .board { display: grid; grid-template-columns: repeat(3, 64px); gap: 6px; }
    [data-cell] { width: 64px; height: 64px; font-size: 28px; }
  </style>
</head>
<body>
  <main data-game-state="playing" data-winner="">
    <p data-game-status aria-live="polite">Vez de X</p>
    <section class="board" aria-label="Tabuleiro">
      <button type="button" data-cell="0" data-mark="" aria-label="Célula 1"></button>
      <button type="button" data-cell="1" data-mark="" aria-label="Célula 2"></button>
      <button type="button" data-cell="2" data-mark="" aria-label="Célula 3"></button>
      <button type="button" data-cell="3" data-mark="" aria-label="Célula 4"></button>
      <button type="button" data-cell="4" data-mark="" aria-label="Célula 5"></button>
      <button type="button" data-cell="5" data-mark="" aria-label="Célula 6"></button>
      <button type="button" data-cell="6" data-mark="" aria-label="Célula 7"></button>
      <button type="button" data-cell="7" data-mark="" aria-label="Célula 8"></button>
      <button type="button" data-cell="8" data-mark="" aria-label="Célula 9"></button>
    </section>
    <button type="button" data-game-reset>Reiniciar</button>
  </main>
  <script>
    const board = document.querySelector("[data-game-state]");
    const status = document.querySelector("[data-game-status]");
    const cells = [...document.querySelectorAll("[data-cell]")];
    const reset = document.querySelector("[data-game-reset]");
    const winningLines = [
      [0,1,2], [3,4,5], [6,7,8],
      [0,3,6], [1,4,7], [2,5,8],
      [0,4,8], [2,4,6]
    ];
    let marks = Array(9).fill("");
    let current = "X";

    function setState(state, winner = "") {
      board.dataset.gameState = state;
      board.dataset.winner = winner;
    }
    function checkWinner(mark) {
      return winningLines.some(line => line.every(index => marks[index] === mark));
    }
    function play(index) {
      if (board.dataset.gameState !== "playing" || marks[index]) return;
      marks[index] = current;
      cells[index].dataset.mark = current;
      cells[index].textContent = current;
      if (checkWinner(current)) {
        setState("won", current);
        status.textContent = current + " venceu";
      } else if (marks.every(Boolean)) {
        setState("draw");
        status.textContent = "Empate";
      } else {
        current = current === "X" ? "O" : "X";
        status.textContent = "Vez de " + current;
      }
    }
    cells.forEach((cell, index) => cell.addEventListener("click", () => play(index)));
    reset.addEventListener("click", () => {
      marks = Array(9).fill("");
      current = "X";
      cells.forEach(cell => {
        cell.dataset.mark = "";
        cell.textContent = "";
      });
      setState("playing");
      status.textContent = "Vez de X";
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

    broken_user_calculator = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": BROKEN_STATE_CALCULATOR_HTML}],
        messages=[{
            "role": "user",
            "content": "me gere uma calculadora em html",
        }],
        timeout_seconds=25,
    )
    broken_calculator_codes = {
        item.get("code") for item in broken_user_calculator.get("findings", [])
    }
    required_broken_calculator_codes = {
        "calculator_addition_7_plus_8_failed",
        "calculator_subtraction_9_minus_4_failed",
        "calculator_multiplication_6_times_7_failed",
        "calculator_division_8_by_2_failed",
        "calculator_division_by_zero_unsafe",
    }
    if (
        broken_user_calculator.get("status") != "failed"
        or not required_broken_calculator_codes.issubset(broken_calculator_codes)
    ):
        print("UPLOADED-CALCULATOR STATE REGRESSION WAS NOT REJECTED:")
        print(json.dumps(broken_user_calculator, ensure_ascii=False, indent=2))
        return 1

    game_messages = [{
        "role": "user",
        "content": "Crie um jogo da velha em HTML.",
    }]
    valid_game = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": TIC_TAC_TOE_HTML}],
        messages=game_messages,
        timeout_seconds=25,
    )
    if valid_game.get("status") != "passed":
        print("VALID TIC-TAC-TOE GAME FAILED:")
        print(json.dumps(valid_game, ensure_ascii=False, indent=2))
        return 1
    required_game_checks = {
        "tic_tac_toe_test_contract",
        "tic_tac_toe_x_wins_first_row",
        "tic_tac_toe_vertical_win",
        "tic_tac_toe_diagonal_win",
        "tic_tac_toe_anti_diagonal_win",
        "tic_tac_toe_moves_blocked_after_win",
        "tic_tac_toe_reset",
        "tic_tac_toe_draw",
    }
    missing_game = required_game_checks.difference((valid_game.get("checks") or {}).keys())
    if missing_game:
        print("MISSING TIC-TAC-TOE CHECKS:", sorted(missing_game))
        print(json.dumps(valid_game, ensure_ascii=False, indent=2))
        return 1

    broken_game = TIC_TAC_TOE_HTML.replace(
        "return winningLines.some",
        "return false && winningLines.some",
    )
    invalid_game = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": broken_game}],
        messages=game_messages,
        timeout_seconds=25,
    )
    if invalid_game.get("status") != "failed" or "tic_tac_toe_horizontal_win_not_detected" not in {
        item.get("code") for item in invalid_game.get("findings", [])
    }:
        print("BROKEN TIC-TAC-TOE GAME WAS NOT REJECTED:")
        print(json.dumps(invalid_game, ensure_ascii=False, indent=2))
        return 1

    generic_messages = [{
        "role": "user",
        "content": "Crie um contador interativo em HTML.",
    }]
    generic_cases = [
        {
            "name": "increment counter",
            "steps": [
                {"action": "click", "selector": "#increment"},
                {"action": "expect_text", "selector": "#count", "expected": "1"},
            ],
        },
        {
            "name": "second increment",
            "steps": [
                {"action": "click", "selector": "#increment"},
                {"action": "expect_text", "selector": "#count", "expected": "2"},
            ],
        },
    ]
    generic_valid = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": CLICK_COUNTER_HTML}],
        messages=generic_messages,
        test_cases=generic_cases,
        require_behavioral_tests=True,
        timeout_seconds=25,
    )
    if generic_valid.get("status") != "passed" or (
        generic_valid.get("checks", {}).get("behavior_01_increment_counter") != "passed"
    ):
        print("GENERIC DECLARATIVE BROWSER TEST FAILED:")
        print(json.dumps(generic_valid, ensure_ascii=False, indent=2))
        return 1

    generic_broken = CLICK_COUNTER_HTML.replace("count += 1;", "count += 2;")
    generic_invalid = artifact_runtime_verifier.verify_artifact_bundle(
        [{"filename": "index.html", "content": generic_broken}],
        messages=generic_messages,
        test_cases=generic_cases,
        require_behavioral_tests=True,
        timeout_seconds=25,
    )
    if generic_invalid.get("status") != "failed" or "browser_behavior_test_failed" not in {
        item.get("code") for item in generic_invalid.get("findings", [])
    }:
        print("BROKEN GENERIC INTERACTION WAS NOT REJECTED:")
        print(json.dumps(generic_invalid, ensure_ascii=False, indent=2))
        return 1

        print("Generated artifact Chromium acceptance passed: valid calculator and tic-tac-toe accepted; broken arithmetic and game logic rejected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
