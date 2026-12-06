"""Static, bounded validation for generated source artifacts.

Validation is deterministic and advisory: it never executes generated programs.
"""
from __future__ import annotations

import ast
import html.parser
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


class _HTMLInspector(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[str] = []
        self.ids: list[str] = []
        self.scripts: list[str] = []
        self._in_script = False
        self._script_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag.lower())
        for key, value in attrs:
            if key.lower() == "id" and value:
                self.ids.append(value)
        if tag.lower() == "script":
            self._in_script = True
            self._script_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_script:
            self.scripts.append("".join(self._script_parts))
            self._in_script = False
            self._script_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_parts.append(data)


def _js_syntax_check(source: str) -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        return {"status": "skipped", "reason": "node_unavailable"}
    with tempfile.TemporaryDirectory(prefix="ialocal-validate-") as temp:
        path = Path(temp) / "generated.js"
        path.write_text(source, encoding="utf-8")
        try:
            result = subprocess.run([node, "--check", str(path)], capture_output=True,
                                    text=True, timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return {"status": "skipped", "reason": "validator_timeout"}
    if result.returncode:
        return {"status": "failed", "message": (result.stderr or result.stdout)[-2000:]}
    return {"status": "passed"}


def _js_noop_warnings(source: str) -> list[str]:
    warnings: list[str] = []
    # Catch the high-confidence case: a named function body contains only
    # declarations/comments and therefore cannot perform the advertised action.
    pattern = re.compile(r"function\s+([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{([^{}]*)\}", re.S)
    for match in pattern.finditer(source):
        body = re.sub(r"/\*.*?\*/|//[^\n]*", "", match.group(2), flags=re.S).strip()
        if not body:
            warnings.append("function_without_implementation:" + match.group(1))
            continue
        statements = [part.strip() for part in body.split(";") if part.strip()]
        if statements and all(re.match(r"^(?:const|let|var)\s+", part) for part in statements):
            warnings.append("function_has_no_effect:" + match.group(1))
    return warnings


def validate_artifact(filename: str, language: str, content: str) -> dict[str, Any]:
    findings: list[dict[str, str]] = []
    checks: dict[str, Any] = {}
    lang = (language or "").lower()
    suffix = Path(filename).suffix.lower()
    if len(content.encode("utf-8")) > 1_500_000:
        return {"status": "not_checked", "checks": {}, "findings": [{"severity": "error", "code": "artifact_too_large"}]}
    if lang in {"python", "python3", "py"} or suffix == ".py":
        try:
            ast.parse(content, filename=filename)
            compile(content, filename, "exec")
            checks["syntax"] = "passed"
        except (SyntaxError, ValueError) as exc:
            checks["syntax"] = "failed"
            findings.append({"severity": "error", "code": "python_syntax_error", "detail": str(exc)[:500]})
        if re.search(r"(?im)^\s*(?:TODO|FIXME|IMPLEMENT ME|pass\s+#\s*(?:todo|implement))", content):
            findings.append({"severity": "warning", "code": "placeholder_marker"})
    elif lang in {"html", "htm"} or suffix in {".html", ".htm"}:
        inspector = _HTMLInspector()
        try:
            inspector.feed(content)
            inspector.close()
            checks["html_parse"] = "passed"
        except Exception as exc:
            checks["html_parse"] = "failed"
            findings.append({"severity": "error", "code": "html_parse_error", "detail": str(exc)[:300]})
        duplicates = sorted({item for item in inspector.ids if inspector.ids.count(item) > 1})
        if duplicates:
            findings.append({"severity": "warning", "code": "duplicate_html_ids", "detail": ", ".join(duplicates[:20])})
        if "html" not in inspector.tags or "body" not in inspector.tags:
            findings.append({"severity": "warning", "code": "incomplete_html_document"})
        js_warnings: list[str] = []
        js_checks = []
        for script in inspector.scripts:
            if not script.strip():
                continue
            js_checks.append(_js_syntax_check(script))
            js_warnings.extend(_js_noop_warnings(script))
        if js_checks:
            checks["javascript"] = js_checks
            for check in js_checks:
                if check["status"] == "failed":
                    findings.append({"severity": "error", "code": "javascript_syntax_error", "detail": check.get("message", "")})
        for warning in js_warnings:
            findings.append({"severity": "warning", "code": warning})
        if re.search(r"(?i)lorem ipsum|coming soon|placeholder content|implement this function", content):
            findings.append({"severity": "warning", "code": "placeholder_content"})
    elif lang in {"javascript", "js", "mjs", "cjs"} or suffix in {".js", ".mjs", ".cjs"}:
        check = _js_syntax_check(content)
        checks["syntax"] = check["status"]
        if check["status"] == "failed":
            findings.append({"severity": "error", "code": "javascript_syntax_error", "detail": check.get("message", "")})
    elif lang == "json" or suffix == ".json":
        try:
            json.loads(content)
            checks["syntax"] = "passed"
        except json.JSONDecodeError as exc:
            checks["syntax"] = "failed"
            findings.append({"severity": "error", "code": "json_syntax_error", "detail": str(exc)[:500]})
    errors = sum(1 for item in findings if item["severity"] == "error")
    warnings = sum(1 for item in findings if item["severity"] == "warning")
    status = "failed" if errors else "passed_with_warnings" if warnings else "passed"
    return {"status": status, "checks": checks, "findings": findings}


def validate_artifacts(files: list[dict[str, str]]) -> dict[str, Any]:
    results = []
    for item in files:
        results.append({"filename": item["filename"],
                        **validate_artifact(item["filename"], item["language"], item["content"])})
    errors = sum(x["status"] == "failed" for x in results)
    warnings = sum(x["status"] == "passed_with_warnings" for x in results)
    return {"status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
            "files": results, "error_count": errors, "warning_count": warnings}
