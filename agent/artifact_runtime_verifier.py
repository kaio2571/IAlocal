"""Isolated browser verification for generated interactive HTML artifacts.

The verifier blocks network access, runs only in a temporary directory, and never
publishes an artifact unless required runtime checks are available and pass.
"""
from __future__ import annotations

import hashlib
import base64
import functools
import importlib
import http.server
import json
import os
import re
import signal
import subprocess
import sys
from decimal import Decimal, InvalidOperation
import tempfile
import threading
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

MAX_FILES = 12
MAX_FILE_BYTES = 1_500_000
MAX_TOTAL_BYTES = 6_000_000
MAX_REPORT_BYTES = 64_000
DEFAULT_TIMEOUT_SECONDS = 35


def _normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).casefold()
    return "".join(char for char in normalized if not unicodedata.combining(char))


def tic_tac_toe_requested(messages: list[dict[str, Any]] | None) -> bool:
    """Detect explicit tic-tac-toe intent in user turns for deterministic browser checks."""
    text = " ".join(
        str(message.get("content") or "")
        for message in (messages or [])
        if isinstance(message, dict) and message.get("role") == "user"
    )
    normalized = _normalize_text(text)
    return bool(re.search(
        r"\bjogo\s+da\s+velha\b|\btic[\s-]*tac[\s-]*toe\b",
        normalized,
    ))


def _safe_name(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.replace("\\", "/")
    if normalized.startswith("/") or any(part == ".." for part in normalized.split("/")):
        return None
    name = normalized.split("/")[-1]
    if name in {"", ".", ".."} or len(name) > 100:
        return None
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        return None
    return name


def _files_digest(files: list[dict[str, str]]) -> str:
    digest = hashlib.sha256()
    for item in sorted(files, key=lambda entry: entry["filename"].casefold()):
        digest.update(item["filename"].encode("utf-8"))
        digest.update(b"\0")
        digest.update(item["content"].encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def runtime_verification_required(
    files: list[dict[str, str]], messages: list[dict[str, Any]] | None = None
) -> bool:
    """Require Chromium for HTML that contains executable or interactive behavior."""
    for item in files if isinstance(files, list) else []:
        if not isinstance(item, dict):
            continue
        filename = str(item.get("filename") or "").lower()
        content = item.get("content")
        if not filename.endswith((".html", ".htm")) or not isinstance(content, str):
            continue
        if re.search(
            r"<\s*(?:script|button|input|textarea|select|form|canvas)\b"
            r"|\bon[a-z][a-z0-9_-]*\s*=",
            content,
            re.IGNORECASE,
        ):
            return True
    return False


def _ai_root() -> Path:
    configured = os.environ.get("IALOCAL_AI_ROOT")
    return Path(configured).expanduser() if configured else (
        Path.home() / ".local" / "share" / "ialocal" / "AI"
    )


def _candidate_python_paths() -> list[Path]:
    candidates: list[Path] = []
    configured = os.environ.get("IALOCAL_BROWSER_VERIFY_PYTHON")
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.append(
        _ai_root() / "Agents" / "ialocal-agent" / "browser-verifier" / "bin" / "python"
    )
    candidates.append(Path(sys.executable))
    unique: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _has_playwright(python: Path) -> bool:
    if not python.is_file() or not os.access(python, os.X_OK):
        return False
    try:
        probe = subprocess.run(
            [str(python), "-c", "from playwright.sync_api import sync_playwright"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def verify_artifact_bundle(
    files: list[dict[str, str]],
    *,
    messages: list[dict[str, Any]] | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Run a hermetic Chromium probe, or explicitly fail closed if it is unavailable."""
    required = runtime_verification_required(files, messages)
    report: dict[str, Any] = {
        "status": "not_required" if not required else "unavailable",
        "required": required,
        "engine": "chromium",
        "checks": {},
        "findings": [],
    }
    if not required:
        return report
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_invalid_bundle",
        }])
        return report

    safe_files: list[dict[str, str]] = []
    seen: set[str] = set()
    total_bytes = 0
    for item in files:
        if not isinstance(item, dict):
            report.update(status="failed", findings=[{
                "severity": "error", "code": "browser_probe_invalid_file",
            }])
            return report
        name = _safe_name(item.get("filename"))
        content = item.get("content")
        if name is None or not isinstance(content, str) or not content.strip():
            report.update(status="failed", findings=[{
                "severity": "error", "code": "browser_probe_invalid_file",
            }])
            return report
        key = name.casefold()
        if key in seen:
            report.update(status="failed", findings=[{
                "severity": "error", "code": "browser_probe_duplicate_filename",
            }])
            return report
        seen.add(key)
        size = len(content.encode("utf-8", errors="strict"))
        total_bytes += size
        if size > MAX_FILE_BYTES or total_bytes > MAX_TOTAL_BYTES:
            report.update(status="failed", findings=[{
                "severity": "error", "code": "browser_probe_bundle_too_large",
            }])
            return report
        safe_files.append({"filename": name, "content": content})

    html_files = [
        item for item in safe_files
        if item["filename"].lower().endswith((".html", ".htm"))
    ]
    if len(html_files) != 1:
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_requires_one_entry_html",
        }])
        return report

    python = next((path for path in _candidate_python_paths() if _has_playwright(path)), None)
    if python is None:
        report["findings"] = [{
            "severity": "error",
            "code": "browser_verifier_unavailable",
            "detail": "Install the isolated Playwright runtime with agent/install-artifact-browser-runtime.sh.",
        }]
        return report

    payload = {
        "files": safe_files,
        "entry": html_files[0]["filename"],
        "calculator": any(
            word in _normalize_text(str(item.get("content") or ""))
            for item in (messages or []) if isinstance(item, dict) and item.get("role") == "user"
            for word in ("calculadora", "calculator")
        ),
        "tic_tac_toe": tic_tac_toe_requested(messages),
        "timeout_seconds": max(8, min(int(timeout_seconds), 50)),
    }
    script = Path(__file__).resolve()
    runtime_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    managed_root = _ai_root() / "Agents" / "ialocal-agent" / "browser-verifier"
    managed_python = managed_root / "bin" / "python"
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        runtime_env["PLAYWRIGHT_BROWSERS_PATH"] = os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    elif python.resolve() == managed_python.resolve():
        runtime_env["PLAYWRIGHT_BROWSERS_PATH"] = str(managed_root / "browsers")
    else:
        runtime_env.pop("PLAYWRIGHT_BROWSERS_PATH", None)
    probe_process: subprocess.Popen[str] | None = None
    try:
        probe_process = subprocess.Popen(
            [str(python), str(script), "--probe"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=runtime_env,
            start_new_session=True,
        )
        stdout, stderr = probe_process.communicate(
            input=json.dumps(payload, ensure_ascii=False),
            timeout=payload["timeout_seconds"] + 8,
        )
        return_code = probe_process.returncode
    except subprocess.TimeoutExpired:
        if probe_process is not None:
            try:
                os.killpg(probe_process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError:
                probe_process.kill()
            probe_process.communicate()
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_timeout",
            "detail": "The isolated browser process group was terminated.",
        }])
        return report
    except OSError as exc:
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_start_failed",
            "detail": type(exc).__name__,
        }])
        return report

    if len(stdout.encode("utf-8", errors="replace")) > MAX_REPORT_BYTES:
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_report_too_large",
        }])
        return report
    try:
        result = json.loads(stdout)
    except (TypeError, json.JSONDecodeError):
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_invalid_report",
            "detail": stderr[-500:],
        }])
        return report
    if not isinstance(result, dict):
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_process_failed",
            "detail": stderr[-500:],
        }])
        return report
    if result.get("status") == "failed":
        findings = result.get("findings") if isinstance(result.get("findings"), list) else [{
            "severity": "error", "code": "browser_probe_failed",
        }]
        if result.get("error") and findings:
            findings = [dict(item) for item in findings if isinstance(item, dict)]
            findings[0]["detail"] = str(result["error"])[:500]
        report.update(
            status="failed",
            checks=result.get("checks") if isinstance(result.get("checks"), dict) else {},
            findings=findings,
        )
        return report
    if return_code != 0 or result.get("status") != "passed":
        report.update(status="failed", findings=[{
            "severity": "error", "code": "browser_probe_process_failed",
            "detail": str(result.get("error") or stderr)[-500:],
        }])
        return report

    report.update(
        status="passed",
        checks=result.get("checks") if isinstance(result.get("checks"), dict) else {},
        findings=[],
        browser=result.get("browser", "Chromium"),
        files_sha256=_files_digest(safe_files),
        duration_ms=result.get("duration_ms"),
    )
    return report


def merge_runtime_report(
    static_report: dict[str, Any], runtime_report: dict[str, Any]
) -> dict[str, Any]:
    """Attach runtime evidence and convert any required runtime failure into a blocking error."""
    report = dict(static_report)
    report["runtime"] = runtime_report
    status = runtime_report.get("status")
    if status in {"passed", "not_required"}:
        return report
    findings = list(report.get("findings") or [])
    code = (
        "artifact_browser_verification_unavailable"
        if status == "unavailable"
        else "artifact_browser_verification_failed"
    )
    findings.append({
        "severity": "error",
        "code": code,
        "detail": str((runtime_report.get("findings") or [{}])[0].get("code", ""))[:240]
        if runtime_report.get("findings") else "",
    })
    report["findings"] = findings
    report["error_count"] = int(report.get("error_count") or 0) + 1
    report["status"] = "failed"
    report.setdefault("checks", {})["runtime"] = "failed"
    return report


def _probe_main() -> int:
    try:
        payload = json.load(sys.stdin)
        files = payload.get("files")
        entry = payload.get("entry")
        if not isinstance(files, list) or not isinstance(entry, str):
            raise ValueError("invalid_probe_payload")
        sync_playwright = importlib.import_module("playwright.sync_api").sync_playwright
        result = _run_playwright_probe(
            sync_playwright,
            files,
            entry,
            calculator=payload.get("calculator") is True,
            tic_tac_toe=payload.get("tic_tac_toe") is True,
            timeout_seconds=max(8, min(int(payload.get("timeout_seconds") or 20), 50)),
        )
        sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0 if result.get("status") == "passed" else 1
    except Exception as exc:
        sys.stdout.write(json.dumps({
            "status": "failed",
            "error": type(exc).__name__ + ":" + str(exc)[:400],
            "findings": [{"severity": "error", "code": "browser_probe_exception"}],
        }, ensure_ascii=False))
        return 1


def _run_playwright_probe(
    sync_playwright: Any,
    files: list[dict[str, str]],
    entry: str,
    *,
    calculator: bool,
    tic_tac_toe: bool = False,
    timeout_seconds: int,
) -> dict[str, Any]:
    import time

    started = time.monotonic()
    findings: list[dict[str, str]] = []
    checks: dict[str, Any] = {}
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return {
            "status": "failed",
            "browser": "Chromium",
            "checks": {},
            "findings": [{
                "severity": "error",
                "code": "browser_probe_refuses_root",
                "detail": "Run the IAlocal Agent as an unprivileged user so Chromium can keep its sandbox enabled.",
            }],
            "duration_ms": round((time.monotonic() - started) * 1000, 1),
        }
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []
    blocked_network: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ialocal-artifact-browser-") as temp:
        root = Path(temp).resolve()
        for item in files:
            name = _safe_name(item.get("filename"))
            if name is None:
                raise ValueError("unsafe_artifact_filename")
            target = (root / name).resolve()
            if root not in target.parents:
                raise ValueError("artifact_path_escape")
            target.write_text(item["content"], encoding="utf-8")
        entry_path = (root / entry).resolve()
        if root not in entry_path.parents or not entry_path.is_file():
            raise ValueError("artifact_entry_missing")
        entry_source = entry_path.read_text(encoding="utf-8")
        has_explicit_favicon = bool(re.search(
            r"""<link\b[^>]*rel=["'](?:shortcut\s+)?icon["'][^>]*>""",
            entry_source,
            re.IGNORECASE,
        ))
        if not has_explicit_favicon and not (root / "favicon.ico").exists():
            (root / "favicon.ico").write_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/f2cAAAAASUVORK5CYII="
            ))

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            request_count = 0
            request_lock = threading.Lock()
            max_requests = 200

            def log_message(self, _format: str, *_args: Any) -> None:
                return

            def _allow_request(self) -> bool:
                with self.request_lock:
                    type(self).request_count += 1
                    return type(self).request_count <= self.max_requests

            def do_GET(self) -> None:
                if not self._allow_request():
                    self.send_error(429, "artifact verification request limit exceeded")
                    return
                super().do_GET()

            def do_HEAD(self) -> None:
                if not self._allow_request():
                    self.send_error(429, "artifact verification request limit exceeded")
                    return
                super().do_HEAD()

        server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0),
            functools.partial(QuietHandler, directory=str(root)),
        )
        server.daemon_threads = True
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        local_origin = "http://127.0.0.1:" + str(server.server_port)
        browser = None
        try:
            with sync_playwright() as playwright:
                launch_args = [
                    "--disable-dev-shm-usage",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                ]
                browser = playwright.chromium.launch(
                    headless=True,
                    channel="chromium",
                    chromium_sandbox=True,
                    args=launch_args,
                )
                try:
                    context = browser.new_context(
                        viewport={"width": 1280, "height": 900},
                        service_workers="block",
                        accept_downloads=False,
                        java_script_enabled=True,
                    )
                    page = context.new_page()
                    context.on("page", lambda popup: popup.close())
                    page.set_default_timeout(3500)

                    def network_guard(route: Any) -> None:
                        parsed = urlparse(route.request.url)
                        if parsed.scheme in {"data", "blob", "about"} or (
                            parsed.scheme == "http" and parsed.netloc == urlparse(local_origin).netloc
                        ):
                            route.continue_()
                        else:
                            blocked_network.append(route.request.url[:240])
                            route.abort("blockedbyclient")

                    def websocket_guard(websocket: Any) -> None:
                        blocked_network.append(str(getattr(websocket, "url", "websocket"))[:240])
                        websocket.close()

                    context.route("**/*", network_guard)
                    if hasattr(context, "route_web_socket"):
                        context.route_web_socket("**/*", websocket_guard)
                    else:
                        findings.append({
                            "severity": "error",
                            "code": "browser_websocket_guard_unavailable",
                        })
                    page.on("pageerror", lambda exc: page_errors.append(str(exc)[:400]))
                    page.on(
                        "console",
                        lambda message: console_errors.append(message.text[:400])
                        if message.type == "error" else None,
                    )
                    page.on(
                        "requestfailed",
                        lambda request: failed_requests.append(
                            request.url[:240] + " · " + str(request.failure or "")
                        ) if urlparse(request.url).netloc == urlparse(local_origin).netloc else None,
                    )
                    page.on(
                        "response",
                        lambda response: failed_requests.append(
                            response.url[:240] + " · HTTP " + str(response.status)
                        ) if urlparse(response.url).netloc == urlparse(local_origin).netloc
                        and response.status >= 400 else None,
                    )
                    page.goto(
                        local_origin + "/" + entry_path.name,
                        wait_until="load",
                        timeout=timeout_seconds * 1000,
                    )
                    page.wait_for_timeout(150)
                    state = page.evaluate("""() => ({
                        ready: document.readyState,
                        title: document.title || "",
                        bodyText: (document.body?.innerText || "").trim(),
                        buttons: document.querySelectorAll("button,[role='button'],input[type='button'],input[type='submit']").length,
                        controls: document.querySelectorAll("input,textarea,select,button,[role='button']").length,
                        canvas: document.querySelectorAll("canvas").length,
                        doctype: Boolean(document.doctype && document.doctype.name.toLowerCase() === "html")
                    })""")
                    if state.get("ready") != "complete":
                        findings.append({"severity": "error", "code": "browser_document_not_complete"})
                    if not state.get("doctype"):
                        findings.append({"severity": "error", "code": "browser_html5_doctype_missing"})
                    if not state.get("bodyText") and not state.get("controls") and not state.get("canvas"):
                        findings.append({"severity": "error", "code": "browser_page_has_no_visible_content"})
                    checks["document_loaded"] = True
                    checks["visible_content"] = bool(
                        state.get("bodyText") or state.get("controls") or state.get("canvas")
                    )

                    if calculator:
                        controls = page.locator("button,[role='button'],input[type='button'],input[type='submit']")
                        labels = controls.evaluate_all("""els => els.map(el => ({
                            text: (el.innerText || el.textContent || "").trim(),
                            aria: (el.getAttribute("aria-label") || "").trim(),
                            title: (el.getAttribute("title") || "").trim(),
                            value: (el.getAttribute("value") || "").trim()
                        }))""")

                        def norm(value: Any) -> str:
                            return " ".join(str(value or "").replace("\u00a0", " ").split()).casefold()

                        def click_button(*accepted: str) -> bool:
                            wanted = {norm(value) for value in accepted}
                            for index, item in enumerate(labels):
                                names = {
                                    norm(item.get("text")),
                                    norm(item.get("aria")),
                                    norm(item.get("title")),
                                    norm(item.get("value")),
                                }
                                if wanted.intersection(names):
                                    controls.nth(index).click()
                                    return True
                            return False

                        display = page.locator(
                            "#display, #result, #screen, #output, "
                            "[data-testid='calculator-display'], [data-display], "
                            ".calculator-display, .display, output, "
                            "[aria-live='polite'], input[readonly], input"
                        ).first

                        def display_text() -> str:
                            return str(display.evaluate("""el => (
                                "value" in el && el.value !== undefined
                                    ? String(el.value).trim()
                                    : String(el.innerText || el.textContent || "").trim()
                            )"""))

                        def clear_display() -> bool:
                            return click_button("C", "AC", "clear", "limpar", "limpar tudo")

                        def run_operation(
                            label: str,
                            left: str,
                            operators: tuple[str, ...],
                            right: str,
                            expected: str,
                        ) -> None:
                            if not clear_display():
                                findings.append({
                                    "severity": "error",
                                    "code": "calculator_clear_control_missing",
                                })
                                return
                            if not (
                                click_button(left)
                                and click_button(*operators)
                                and click_button(right)
                                and click_button("=", "igual", "calculate", "calcular")
                            ):
                                findings.append({
                                    "severity": "error",
                                    "code": "calculator_" + label + "_controls_missing",
                                })
                                return
                            actual = display_text()
                            try:
                                numeric = Decimal(actual.replace(" ", "").replace(",", "."))
                                matches = numeric == Decimal(expected)
                            except (InvalidOperation, ValueError):
                                matches = False
                            checks["calculator_" + label] = "passed" if matches else "failed"
                            if not matches:
                                findings.append({
                                    "severity": "error",
                                    "code": "calculator_" + label + "_failed",
                                    "detail": "expected " + expected + ", received " + actual[:120],
                                })

                        if not display.count():
                            findings.append({"severity": "error", "code": "calculator_display_missing"})
                        else:
                            run_operation("addition_7_plus_8", "7", ("+", "＋", "add", "somar"), "8", "15")
                            run_operation("subtraction_9_minus_4", "9", ("-", "−", "subtract", "subtrair"), "4", "5")
                            run_operation("multiplication_6_times_7", "6", ("×", "*", "x", "multiply", "multiplicar"), "7", "42")
                            run_operation("division_8_by_2", "8", ("/", "÷", "divide", "dividir"), "2", "4")

                            if clear_display() and (
                                click_button("8")
                                and click_button("/", "÷", "divide", "dividir")
                                and click_button("0")
                                and click_button("=", "igual", "calculate", "calcular")
                            ):
                                division_text = display_text()
                                if (
                                    not division_text
                                    or re.search(r"infinity|\bnan\b|\bnot a number\b", division_text, re.IGNORECASE)
                                    or not re.search(
                                        r"erro|error|invalid|invalido|divis[aã]o por zero|dividir por zero|division by zero|divide by zero",
                                        division_text,
                                        re.IGNORECASE,
                                    )
                                ):
                                    findings.append({
                                        "severity": "error",
                                        "code": "calculator_division_by_zero_unsafe",
                                        "detail": "the calculator did not display an explicit division-by-zero error",
                                    })
                                else:
                                    checks["calculator_division_by_zero"] = "passed"
                            else:
                                findings.append({
                                    "severity": "error",
                                    "code": "calculator_division_by_zero_controls_missing",
                                })

                    if tic_tac_toe:
                        cells = page.locator("[data-cell]")
                        game_state_node = page.locator("[data-game-state]")
                        game_status_node = page.locator("[data-game-status]")
                        reset_button = page.locator("[data-game-reset]")

                        contract_ok = (
                            cells.count() == 9
                            and game_state_node.count() == 1
                            and game_status_node.count() == 1
                            and reset_button.count() == 1
                            and all(
                                cells.nth(index).get_attribute("data-cell") == str(index)
                                and cells.nth(index).get_attribute("data-mark") is not None
                                for index in range(9)
                            )
                            and game_state_node.first.get_attribute("data-winner") is not None
                        )
                        if not contract_ok:
                            findings.append({
                                "severity": "error",
                                "code": "tic_tac_toe_test_contract_missing",
                                "detail": (
                                    "Expected nine [data-cell][data-mark] controls, one "
                                    "[data-game-state][data-winner], one [data-game-status] "
                                    "and one [data-game-reset]."
                                ),
                            })
                            checks["tic_tac_toe_test_contract"] = "failed"
                        else:
                            checks["tic_tac_toe_test_contract"] = "passed"

                            def mark(index: int) -> str:
                                return str(cells.nth(index).get_attribute("data-mark") or "").strip().upper()

                            def game_state() -> str:
                                return str(
                                    game_state_node.first.get_attribute("data-game-state") or ""
                                ).strip().casefold()

                            def winner() -> str:
                                return str(
                                    game_state_node.first.get_attribute("data-winner") or ""
                                ).strip().upper()

                            def status_text() -> str:
                                return _normalize_text(game_status_node.first.inner_text())

                            def add_game_failure(code: str, detail: str = "") -> None:
                                findings.append({
                                    "severity": "error",
                                    "code": code,
                                    **({"detail": detail[:240]} if detail else {}),
                                })

                            try:
                                initial_marks = [mark(index) for index in range(9)]
                                if any(initial_marks):
                                    add_game_failure(
                                        "tic_tac_toe_board_not_empty_at_start",
                                        "all nine cells must start empty",
                                    )
                                checks["tic_tac_toe_board_has_9_cells"] = "passed"

                                cells.nth(0).click()
                                if mark(0) != "X":
                                    add_game_failure("tic_tac_toe_x_did_not_start")
                                cells.nth(0).click()
                                if mark(0) != "X":
                                    add_game_failure("tic_tac_toe_occupied_cell_changed")

                                for index, expected in ((3, "O"), (1, "X"), (4, "O"), (2, "X")):
                                    cells.nth(index).click()
                                    if mark(index) != expected:
                                        add_game_failure(
                                            "tic_tac_toe_turn_alternation_failed",
                                            f"cell {index} expected {expected}, received {mark(index)}",
                                        )

                                if game_state() != "won" or winner() != "X":
                                    add_game_failure(
                                        "tic_tac_toe_horizontal_win_not_detected",
                                        f"state={game_state()}, winner={winner()}",
                                    )
                                elif not re.search(r"venceu|vitoria|wins|won", status_text()):
                                    add_game_failure(
                                        "tic_tac_toe_win_status_missing",
                                        "status must announce the winning player",
                                    )
                                else:
                                    checks["tic_tac_toe_x_wins_first_row"] = "passed"

                                cells.nth(5).click()
                                if mark(5) or game_state() != "won" or winner() != "X":
                                    add_game_failure(
                                        "tic_tac_toe_moves_not_blocked_after_win",
                                        "the board changed after the game had ended",
                                    )
                                else:
                                    checks["tic_tac_toe_moves_blocked_after_win"] = "passed"

                                reset_button.click()
                                reset_ok = (
                                    all(not mark(index) for index in range(9))
                                    and game_state() in {"playing", "active"}
                                    and not winner()
                                )
                                if not reset_ok:
                                    add_game_failure(
                                        "tic_tac_toe_reset_failed",
                                        "reset must clear all cells and restore the playing state",
                                    )
                                else:
                                    checks["tic_tac_toe_reset"] = "passed"

                                def test_win_pattern(label: str, moves: tuple[tuple[int, str], ...]) -> None:
                                    reset_button.click()
                                    for index, expected in moves:
                                        cells.nth(index).click()
                                        if mark(index) != expected:
                                            add_game_failure(
                                                "tic_tac_toe_" + label + "_turn_order_failed",
                                                f"cell {index} expected {expected}, received {mark(index)}",
                                            )
                                            return
                                    if game_state() != "won" or winner() != "X":
                                        add_game_failure(
                                            "tic_tac_toe_" + label + "_not_detected",
                                            f"state={game_state()}, winner={winner()}",
                                        )
                                    elif not re.search(r"venceu|vitoria|wins|won", status_text()):
                                        add_game_failure(
                                            "tic_tac_toe_" + label + "_status_missing",
                                            "status must announce the winning player",
                                        )
                                    else:
                                        checks["tic_tac_toe_" + label] = "passed"

                                test_win_pattern(
                                    "vertical_win",
                                    ((0, "X"), (1, "O"), (3, "X"), (2, "O"), (6, "X")),
                                )
                                test_win_pattern(
                                    "diagonal_win",
                                    ((0, "X"), (1, "O"), (4, "X"), (2, "O"), (8, "X")),
                                )
                                test_win_pattern(
                                    "anti_diagonal_win",
                                    ((2, "X"), (0, "O"), (4, "X"), (1, "O"), (6, "X")),
                                )
                                reset_button.click()

                                draw_moves = (
                                    (0, "X"), (1, "O"), (2, "X"),
                                    (4, "O"), (3, "X"), (5, "O"),
                                    (7, "X"), (6, "O"), (8, "X"),
                                )
                                for index, expected in draw_moves:
                                    cells.nth(index).click()
                                    if mark(index) != expected:
                                        add_game_failure(
                                            "tic_tac_toe_draw_turn_order_failed",
                                            f"cell {index} expected {expected}, received {mark(index)}",
                                        )
                                        break
                                draw_ok = game_state() == "draw" and not winner()
                                if not draw_ok:
                                    add_game_failure(
                                        "tic_tac_toe_draw_not_detected",
                                        f"state={game_state()}, winner={winner()}",
                                    )
                                elif not re.search(r"empate|draw|tie", status_text()):
                                    add_game_failure(
                                        "tic_tac_toe_draw_status_missing",
                                        "status must announce a draw",
                                    )
                                else:
                                    checks["tic_tac_toe_draw"] = "passed"
                            except Exception as exc:
                                add_game_failure(
                                    "tic_tac_toe_interaction_failed",
                                    type(exc).__name__ + ": " + str(exc),
                                )

                    if blocked_network:
                        findings.append({
                            "severity": "error",
                            "code": "browser_external_network_dependency",
                            "detail": blocked_network[0][:180],
                        })
                    if failed_requests:
                        findings.append({
                            "severity": "error",
                            "code": "browser_local_resource_failed",
                            "detail": failed_requests[0][:180],
                        })
                    if page_errors:
                        findings.append({
                            "severity": "error",
                            "code": "browser_page_exception",
                            "detail": page_errors[0][:180],
                        })
                    if console_errors:
                        findings.append({
                            "severity": "error",
                            "code": "browser_console_error",
                            "detail": console_errors[0][:180],
                        })
                    context.close()
                finally:
                    if browser is not None:
                        browser.close()
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=1)

    return {
        "status": "failed" if findings else "passed",
        "browser": "Chromium",
        "checks": checks,
        "findings": findings,
        "duration_ms": round((time.monotonic() - started) * 1000, 1),
    }


if __name__ == "__main__" and sys.argv[1:] == ["--probe"]:
    raise SystemExit(_probe_main())
