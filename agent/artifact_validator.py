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
import unicodedata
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



class _HTMLPreviewInspector(html.parser.HTMLParser):
    """Inspect whether a partial HTML checkpoint has enough visible structure.

    This parser is intentionally non-executing. It does not run scripts, CSS,
    custom elements, external resources, or browser event handlers.
    """

    _CONTENT_TAGS = frozenset({
        "main", "header", "nav", "section", "article", "aside", "div",
        "h1", "h2", "h3", "h4", "p", "ul", "ol", "li", "table",
        "figure", "img", "svg", "canvas", "button",
    })
    _IGNORED_CONTENT = frozenset({"script", "style", "template", "noscript"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.has_html = False
        self.has_head = False
        self.has_body = False
        self.in_body = False
        self.ignored_stack: list[str] = []
        self.body_tags: set[str] = set()
        self.visible_text_chars = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        if name == "html":
            self.has_html = True
        elif name == "head":
            self.has_head = True
        elif name == "body":
            self.has_body = True
            self.in_body = True
        if name in self._IGNORED_CONTENT:
            self.ignored_stack.append(name)
            return
        if self.in_body and not self.ignored_stack and name in self._CONTENT_TAGS:
            self.body_tags.add(name)

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name in self._IGNORED_CONTENT:
            for index in range(len(self.ignored_stack) - 1, -1, -1):
                if self.ignored_stack[index] == name:
                    del self.ignored_stack[index:]
                    break
        if name == "body":
            self.in_body = False

    def handle_data(self, data: str) -> None:
        if self.in_body and not self.ignored_stack:
            self.visible_text_chars += len(data.strip())


def inspect_html_preview(content: str) -> dict[str, Any]:
    """Assess renderability of a persisted HTML checkpoint without executing it."""
    if not isinstance(content, str) or not content.strip():
        return {
            "status": "awaiting_structure",
            "reason": "html_empty",
            "has_html": False,
            "has_head": False,
            "has_body": False,
            "body_elements": 0,
            "visible_text_chars": 0,
        }
    try:
        byte_length = len(content.encode("utf-8", errors="strict"))
    except UnicodeEncodeError:
        return {
            "status": "blocked",
            "reason": "html_invalid_encoding",
            "has_html": False,
            "has_head": False,
            "has_body": False,
            "body_elements": 0,
            "visible_text_chars": 0,
        }
    if byte_length > 1_500_000:
        return {
            "status": "blocked",
            "reason": "artifact_too_large",
            "has_html": False,
            "has_head": False,
            "has_body": False,
            "body_elements": 0,
            "visible_text_chars": 0,
        }

    inspector = _HTMLPreviewInspector()
    try:
        inspector.feed(content)
        inspector.close()
    except Exception:
        return {
            "status": "blocked",
            "reason": "html_parse_error",
            "has_html": inspector.has_html,
            "has_head": inspector.has_head,
            "has_body": inspector.has_body,
            "body_elements": len(inspector.body_tags),
            "visible_text_chars": inspector.visible_text_chars,
        }

    enough_body = bool(inspector.body_tags) or inspector.visible_text_chars >= 8
    renderable = inspector.has_html and inspector.has_body and enough_body
    return {
        "status": "renderable" if renderable else "awaiting_structure",
        "reason": "structure_available" if renderable else (
            "html_root_missing" if not inspector.has_html else
            "html_body_missing" if not inspector.has_body else
            "visible_body_content_missing"
        ),
        "has_html": inspector.has_html,
        "has_head": inspector.has_head,
        "has_body": inspector.has_body,
        "body_elements": len(inspector.body_tags),
        "visible_text_chars": inspector.visible_text_chars,
    }


def _js_syntax_check(source: str, *, module: bool = True) -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        return {"status": "skipped", "reason": "node_unavailable"}
    with tempfile.TemporaryDirectory(prefix="ialocal-validate-") as temp:
        path = Path(temp) / "generated.js"
        path.write_text(source, encoding="utf-8")
        try:
            if module:
                # Browser JS is parsed as a module to reject illegal top-level returns.
                result = subprocess.run(
                    [node, "--input-type=module", "--check", "-"],
                    input=source, capture_output=True, text=True,
                    timeout=5, check=False,
                )
            else:
                # Explicit .cjs artifacts retain Node's CommonJS wrapper semantics.
                result = subprocess.run(
                    [node, "--check", str(path)],
                    capture_output=True, text=True, timeout=5, check=False,
                )
        except (OSError, subprocess.TimeoutExpired):
            return {"status": "skipped", "reason": "validator_timeout"}
    if result.returncode:
        return {"status": "failed", "message": (result.stderr or result.stdout)[-2000:]}
    return {"status": "passed"}


def _html5_external_check(source: str) -> dict[str, Any]:
    """Run optional offline HTML-Validate when the user has installed it locally."""
    executable = shutil.which("html-validate")
    if not executable:
        return {"status": "skipped", "reason": "html_validate_unavailable"}

    with tempfile.TemporaryDirectory(prefix="ialocal-html-validate-") as temp:
        root = Path(temp)
        html_path = root / "index.html"
        config_path = root / ".htmlvalidate.json"
        try:
            html_path.write_text(source, encoding="utf-8")
            config_path.write_text(
                json.dumps({"extends": ["html-validate:recommended"]}),
                encoding="utf-8",
            )
            result = subprocess.run(
                [executable, "--formatter", "json", "index.html"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
            return {
                "status": "skipped",
                "reason": "html_validate_runtime_unavailable",
                "detail": type(exc).__name__,
            }

        if result.returncode == 0:
            return {"status": "passed", "engine": "html-validate"}

        try:
            payload = json.loads(result.stdout or "[]")
        except (TypeError, json.JSONDecodeError):
            return {
                "status": "skipped",
                "reason": "html_validate_report_unreadable",
            }
        reports = payload if isinstance(payload, list) else (
            payload.get("results") if isinstance(payload, dict) else None
        )
        if not isinstance(reports, list):
            return {
                "status": "skipped",
                "reason": "html_validate_report_unreadable",
            }

        errors: list[str] = []
        for report in reports[:8]:
            if not isinstance(report, dict):
                continue
            messages = report.get("messages")
            if not isinstance(messages, list):
                continue
            for message in messages[:80]:
                if not isinstance(message, dict):
                    continue
                severity = message.get("severity")
                if severity not in {2, "error"}:
                    continue
                line = message.get("line")
                column = message.get("column")
                location = (
                    f"{line}:{column}" if isinstance(line, int) and isinstance(column, int)
                    else "localização desconhecida"
                )
                rule = str(message.get("ruleId") or "html_validation")[:100]
                detail = " ".join(str(message.get("message") or "").split())[:240]
                errors.append(f"{location} {rule}: {detail}")
                if len(errors) >= 12:
                    break
            if len(errors) >= 12:
                break
        if errors:
            return {
                "status": "failed",
                "engine": "html-validate",
                "error_count": len(errors),
                "detail": " | ".join(errors)[:1800],
            }
        return {
            "status": "skipped",
            "reason": "html_validate_exit_without_error_diagnostics",
        }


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
            html_validate = _html5_external_check(content)
            checks["html_validate"] = html_validate
            if html_validate.get("status") == "failed":
                findings.append({
                    "severity": "error",
                    "code": "html5_validation_error",
                    "detail": str(html_validate.get("detail") or "")[:1800],
                })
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
        check = _js_syntax_check(
            content,
            module=not (lang == "cjs" or suffix == ".cjs"),
        )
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


class _BundleHTMLInspector(html.parser.HTMLParser):
    """Collect DOM and local asset references for bundle-level checks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.classes: set[str] = set()
        self.tags: set[str] = set()
        self.assets: list[tuple[str, str]] = []
        self.inline_scripts: list[str] = []
        self.inline_styles: list[str] = []
        self._script: list[str] | None = None
        self._style: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        values = {str(key).lower(): value for key, value in attrs}
        self.tags.add(name)
        identifier = values.get("id")
        if isinstance(identifier, str) and identifier:
            self.ids.add(identifier)
        classes = values.get("class")
        if isinstance(classes, str):
            self.classes.update(part for part in classes.split() if part)
        if name == "script":
            src = values.get("src")
            if isinstance(src, str) and src.strip():
                self.assets.append(("script", src.strip()))
            else:
                self._script = []
        elif name == "link":
            rel = str(values.get("rel") or "").lower().split()
            href = values.get("href")
            if "stylesheet" in rel and isinstance(href, str) and href.strip():
                self.assets.append(("stylesheet", href.strip()))
        elif name == "style":
            self._style = []

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name == "script" and self._script is not None:
            self.inline_scripts.append("".join(self._script))
            self._script = None
        elif name == "style" and self._style is not None:
            self.inline_styles.append("".join(self._style))
            self._style = None

    def handle_data(self, data: str) -> None:
        if self._script is not None:
            self._script.append(data)
        if self._style is not None:
            self._style.append(data)


def _strip_css_comments_and_strings(source: str) -> str:
    """Remove comments and quoted contents before checking CSS delimiters."""
    output: list[str] = []
    index = 0
    quote: str | None = None
    while index < len(source):
        if quote is not None:
            if source[index] == "\\":
                index += 2
                continue
            if source[index] == quote:
                quote = None
            index += 1
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end < 0:
                return ""
            output.append(" ")
            index = end + 2
            continue
        char = source[index]
        if char in {"'", '"'}:
            quote = char
            output.append('""')
            index += 1
            continue
        output.append(char)
        index += 1
    if quote is not None:
        return ""
    return "".join(output)


def _css_syntax_check(source: str) -> dict[str, Any]:
    """Perform bounded structural CSS checks without executing or fetching code."""
    if not isinstance(source, str) or not source.strip():
        return {"status": "failed", "reason": "css_empty"}
    cleaned = _strip_css_comments_and_strings(source)
    if not cleaned.strip():
        return {"status": "failed", "reason": "css_empty_or_unterminated_comment"}

    stack: list[str] = []
    pairs = {")": "(", "]": "["}
    opened_brace = False
    for char in cleaned:
        if char in "{([":
            stack.append(char)
            if char == "{":
                opened_brace = True
        elif char == "}":
            if not stack or stack[-1] != "{":
                return {"status": "failed", "reason": "css_unmatched_closing_brace"}
            stack.pop()
        elif char in ")]":
            if not stack or stack[-1] != pairs[char]:
                return {"status": "failed", "reason": "css_mismatched_delimiter"}
            stack.pop()
    if stack:
        return {"status": "failed", "reason": "css_unclosed_delimiter"}
    if not opened_brace:
        return {"status": "failed", "reason": "css_rule_missing"}

    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", cleaned):
        selector = match.group(1).strip()
        body = match.group(2).strip()
        if not selector:
            return {"status": "failed", "reason": "css_empty_selector"}
        if not selector.startswith("@"):
            declarations = [part.strip() for part in body.split(";") if part.strip()]
            if declarations and any(":" not in part for part in declarations):
                return {"status": "failed", "reason": "css_invalid_declaration"}
    return {"status": "passed"}


def _safe_local_asset_name(value: str) -> str | None:
    raw = value.split("#", 1)[0].split("?", 1)[0].strip()
    if not raw or raw.startswith(("#", "//")):
        return None
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw):
        return None
    name = raw.replace("\\", "/").split("/")[-1]
    return name.casefold() if name else None


def prefers_single_html_output(messages: list[dict[str, Any]]) -> bool:
    """Choose one self-contained HTML for small browser tools unless files are explicitly split."""
    latest = next(
        (
            item.get("content", "")
            for item in reversed(messages)
            if isinstance(item, dict) and item.get("role") == "user"
            and isinstance(item.get("content"), str)
        ),
        "",
    )
    normalized = unicodedata.normalize("NFKD", latest).casefold()
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    explicit_multiple = bool(re.search(
        r"\b(?:tres|3|varios|multiplos|separados|multiple|separate)\s+arquivos?\b"
        r"|\barquivos?\s+separados\b|\bmultiple\s+files\b|\bseparate\s+files\b",
        normalized,
    ))
    small_tool = bool(re.search(
        r"\b(?:calculadora|calculator|conversor|cronometro|timer|contador)\b",
        normalized,
    ))
    web_request = bool(re.search(
        r"\b(?:html|pagina\s+web|site\s+simples|ferramenta\s+web|web\s+app)\b",
        normalized,
    ))
    explicit_single_html = bool(re.search(
        r"\b(?:um|uma|1)\s+unico\s+(?:html|arquivo\s+html|ficheiro\s+html)\b"
        r"|\b(?:single|one)[ -]file\s+html\b|\bunico\s+arquivo\s+html\b"
        r"|\b(?:single|one)\s+(?:index\.)?html\b",
        normalized,
    ))
    direct_generation = bool(re.search(
        r"\\b(?:crie|criar|faca|fazer|faz|gere|gerar|desenvolva|desenvolver|"
        r"implemente|implementar|construa|construir|produza|produzir|monte|montar|"
        r"entregue|entregar)\\b",
        normalized,
    ))
    explicit_non_html_language = bool(re.search(
        r"\\b(?:em|no|na|in|using|written\\s+in)\\s+"
        r"(?:python|rust|java|javascript|typescript|c\\+\\+|c#|go|ruby|bash)\\b"
        r"|\\b(?:python|rust|java|javascript|typescript|c\\+\\+|c#|go|ruby|bash)"
        r"\\s+(?:script|programa|program|file|arquivo)\\b",
        normalized,
    ))
    small_tool_request = small_tool and (web_request or direct_generation)
    return (
        (small_tool_request or explicit_single_html)
        and not explicit_multiple
        and not explicit_non_html_language
    )


def single_file_output_requested(messages: list[dict[str, Any]]) -> bool:
    """Detect an explicit one-file deliverable without assuming that it must be HTML."""
    latest = next(
        (
            item.get("content", "")
            for item in reversed(messages)
            if isinstance(item, dict) and item.get("role") == "user"
            and isinstance(item.get("content"), str)
        ),
        "",
    )
    normalized = unicodedata.normalize("NFKD", latest).casefold()
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    explicit_multiple = bool(re.search(
        r"\b(?:tres|3|varios|multiplos)\s+arquivos?\b"
        r"|\barquivos?\s+separados\b|\bmultiple\s+files\b|\bseparate\s+files\b",
        normalized,
    ))
    explicit_single = bool(re.search(
        r"\b(?:um|uma|1)\s+unico\s+(?:arquivo|ficheiro|file|html|documento)\b"
        r"|\b(?:apenas|somente|so)\s+(?:um|uma|1)\s+(?:arquivo|ficheiro|file)\b"
        r"|\b(?:arquivo|ficheiro)\s+unico\b"
        r"|\b(?:single|one)[ -]file\b|\bone\s+single\s+file\b",
        normalized,
    ))
    return explicit_single and not explicit_multiple


ARTIFACT_REPAIRABLE_ERROR_CODES = frozenset({
    "ollama_output_token_limit",
    "ollama_artifact_bundle_validation_failed",
    "chat_artifact_release_gate_failed",
    "chat_artifact_single_file_contract_violated",
    "ollama_invalid_file_json",
    "ollama_invalid_file_payload",
    "ollama_invalid_file_content",
    "ollama_duplicate_file_name",
    "ollama_single_file_limit_exceeded",
    "ollama_files_too_large",
    "development_pack_artifact_validation_failed",
    "development_pack_artifact_json_invalid",
    "development_pack_artifact_payload_invalid",
    "development_pack_single_file_contract_failed",
    "development_pack_artifact_empty",
    "development_pack_artifacts_too_large",
    "development_pack_artifact_duplicate_name",
    "development_pack_single_file_must_be_html",
    "development_pack_invalid_single_html_contract",
})


def is_artifact_repairable_error(error_code: Any) -> bool:
    """Return whether a bounded repair may address a generation/validation failure."""
    return isinstance(error_code, str) and error_code in ARTIFACT_REPAIRABLE_ERROR_CODES


def contains_javascript_syntax_error(details: Any) -> bool:
    """Detect parser failures in bounded validation reports, including nested retries."""
    pending: list[Any] = [details]
    inspected = 0
    while pending and inspected < 512:
        current = pending.pop()
        inspected += 1
        if isinstance(current, dict):
            finding_code = current.get("code")
            if finding_code == "javascript_syntax_error":
                return True
            if (
                finding_code in {"browser_page_exception", "browser_console_error"}
                and re.search(r"\bSyntaxError\b", str(current.get("detail") or ""), re.IGNORECASE)
            ):
                return True
            for key in (
                "findings", "validation", "repair_validation", "runtime",
                "files", "repair_history",
            ):
                nested = current.get(key)
                if isinstance(nested, (dict, list)):
                    pending.append(nested)
        elif isinstance(current, list):
            pending.extend(current[:128])
    return False


def build_artifact_repair_feedback(error_code: Any, details: Any) -> dict[str, Any]:
    """Normalize validator evidence into small, safe feedback for one repair attempt.

    Only machine-generated finding codes and bounded diagnostic text are forwarded.
    Generated source code and arbitrary model output are deliberately excluded.
    """
    code = str(error_code or "artifact_validation_failed").strip()[:120]
    root = details if isinstance(details, dict) else {}
    report = root.get("validation") if isinstance(root.get("validation"), dict) else root
    findings: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def add_finding(item: Any, fallback_filename: str = "") -> None:
        if not isinstance(item, dict) or str(item.get("severity") or "error").lower() != "error":
            return
        finding_code = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(item.get("code") or code))[:120]
        filename = re.sub(r"[\x00-\x1f]", " ", str(item.get("filename") or fallback_filename))[:100]
        detail = " ".join(str(item.get("detail") or "").split())[:640]
        key = (finding_code, filename, detail)
        if key in seen or len(findings) >= 24:
            return
        seen.add(key)
        findings.append({"code": finding_code, "filename": filename, "detail": detail})

    for item in report.get("findings", []) if isinstance(report.get("findings"), list) else []:
        add_finding(item)
    runtime = report.get("runtime") if isinstance(report.get("runtime"), dict) else {}
    for item in runtime.get("findings", []) if isinstance(runtime.get("findings"), list) else []:
        add_finding(item)
    for file_report in report.get("files", []) if isinstance(report.get("files"), list) else []:
        if not isinstance(file_report, dict):
            continue
        for item in file_report.get("findings", []) if isinstance(file_report.get("findings"), list) else []:
            add_finding(item, str(file_report.get("filename") or "")[:100])

    failed_checks: list[str] = []
    checks = report.get("checks")
    if isinstance(checks, dict):
        for name, value in checks.items():
            if value is False or str(value).strip().lower() in {"failed", "error", "false"}:
                failed_checks.append(re.sub(r"[^a-zA-Z0-9_.-]", "_", str(name))[:120])
                if len(failed_checks) >= 24:
                    break

    if not findings:
        if code == "ollama_output_token_limit":
            fallback_code = "output_token_budget_reached"
            fallback_detail = (
                "A geração atingiu o limite de saída e o JSON parcial foi descartado. "
                "Gere novamente o artefato COMPLETO em uma versão mais compacta: reduza comentários, "
                "espaços e estilos redundantes, mas preserve os requisitos e as funcionalidades. "
                "Nunca omita blocos obrigatórios nem retorne somente um fragmento."
            )
        else:
            fallback_code = re.sub(r"[^a-zA-Z0-9_.-]", "_", code)[:120]
            fallback_detail = (
                "A saída anterior não satisfez o contrato estruturado. "
                "Reproduza o artefato completo e corrija a causa."
            )
        findings.append({
            "code": fallback_code,
            "filename": "",
            "detail": fallback_detail,
        })
    return {
        "schema_version": 1,
        "error_code": code,
        "findings": findings,
        "failed_checks": failed_checks,
    }


def artifact_validation_is_acceptable(report: Any) -> bool:
    """Fail closed unless the bundle validator returned a complete, error-free report."""
    if not isinstance(report, dict):
        return False
    if report.get("status") not in {"passed", "passed_with_warnings"}:
        return False
    if type(report.get("error_count")) is not int or report["error_count"] != 0:
        return False
    findings = report.get("findings")
    files = report.get("files")
    if not isinstance(findings, list) or not isinstance(files, list) or not files:
        return False
    if any(not isinstance(item, dict) or item.get("severity") == "error" for item in findings):
        return False
    for item in files:
        if not isinstance(item, dict) or item.get("status") not in {"passed", "passed_with_warnings"}:
            return False
    return True


def validate_artifact_bundle(
    files: list[dict[str, str]], *, require_single_html: bool = False
) -> dict[str, Any]:
    """Validate generated files as one deliverable, including cross-file contracts."""
    if not isinstance(files, list) or not files:
        return {
            "status": "failed", "files": [],
            "findings": [{"severity": "error", "code": "artifact_bundle_empty"}],
            "error_count": 1, "warning_count": 0,
        }

    normalized: list[dict[str, str]] = []
    names: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            return {
                "status": "failed", "files": [],
                "findings": [{"severity": "error", "code": "artifact_bundle_invalid_file"}],
                "error_count": 1, "warning_count": 0,
            }
        filename = item.get("filename")
        language = item.get("language")
        content = item.get("content")
        if not all(isinstance(value, str) for value in (filename, language, content)):
            return {
                "status": "failed", "files": [],
                "findings": [{"severity": "error", "code": "artifact_bundle_invalid_file"}],
                "error_count": 1, "warning_count": 0,
            }
        key = filename.replace("\\", "/").split("/")[-1].casefold()
        if not key or key in names:
            return {
                "status": "failed", "files": [],
                "findings": [{"severity": "error", "code": "artifact_bundle_duplicate_filename"}],
                "error_count": 1, "warning_count": 0,
            }
        names.add(key)
        normalized.append({"filename": filename, "language": language, "content": content})

    per_file: list[dict[str, Any]] = []
    bundle_findings: list[dict[str, str]] = []
    if require_single_html:
        if len(normalized) != 1:
            bundle_findings.append({
                "severity": "error",
                "code": "single_html_contract_violated",
                "detail": "expected_exactly_one_file",
            })
        elif (
            Path(normalized[0]["filename"]).name.casefold() != "index.html"
            or Path(normalized[0]["filename"]).suffix.casefold() not in {".html", ".htm"}
        ):
            bundle_findings.append({
                "severity": "error",
                "code": "single_html_contract_violated",
                "detail": "expected_index_html",
            })
    html_inspectors: list[_BundleHTMLInspector] = []
    referenced_assets: set[str] = set()
    js_files: list[tuple[str, str]] = []
    css_files: list[tuple[str, str]] = []

    placeholder_patterns = (
        r"(?is)<!--\s*(?:\.\.\.|…|todo\b|fixme\b|adicionar\b|implementar\b|outros\b)",
        r"(?is)/\*\s*(?:\.\.\.|…|todo\b|fixme\b|adicionar\b|implementar\b|outros\b)",
        r"(?im)^\s*//\s*(?:\.\.\.|…|todo\b|fixme\b|adicionar\b|implementar\b|outros\b)",
        r"(?im)^\s*//.*(?:l[oó]gica(?:\s+de)?\s+(?:c[aá]lculo|implementa[cç][aã]o)\s*(?:\.{2,}|…)|(?:implement|adicionar|completar)\s+(?:a\s+)?(?:l[oó]gica|fun[cç][aã]o|c[oó]digo)\s*(?:\.{2,}|…))",
        r"(?i)(?:\.{3,}|…)\s*(?:outros\s+(?:botoes|elementos|itens|arquivos)|more\s+items|remaining\s+code)",
    )

    for item in normalized:
        filename = item["filename"]
        language = item["language"].lower()
        content = item["content"]
        suffix = Path(filename).suffix.lower()
        result = validate_artifact(filename, language, content)
        findings = list(result.get("findings") or [])

        if any(re.search(pattern, content) for pattern in placeholder_patterns):
            findings.append({"severity": "error", "code": "artifact_placeholder_or_instruction"})

        if language == "css" or suffix == ".css":
            css_result = _css_syntax_check(content)
            result.setdefault("checks", {})["css_structure"] = css_result
            if css_result["status"] == "failed":
                findings.append({
                    "severity": "error",
                    "code": "css_syntax_or_structure_invalid",
                    "detail": css_result["reason"],
                })
            css_files.append((filename, content))

        if language in {"html", "htm"} or suffix in {".html", ".htm"}:
            inspector = _BundleHTMLInspector()
            try:
                inspector.feed(content)
                inspector.close()
                html_inspectors.append(inspector)
            except Exception:
                findings.append({"severity": "error", "code": "html_bundle_parse_failed"})

            lower = content.lower()
            required_document_tags = {"html", "head", "body"}
            if "<!doctype html" not in lower or not required_document_tags.issubset(inspector.tags):
                findings.append({"severity": "error", "code": "html_document_incomplete"})
            else:
                result.setdefault("checks", {})["complete_document"] = "passed"

            for script in inspector.inline_scripts:
                js_result = _js_syntax_check(script)
                result.setdefault("checks", {}).setdefault("inline_javascript", []).append(js_result)
                if js_result["status"] == "failed":
                    findings.append({
                        "severity": "error",
                        "code": "javascript_syntax_error",
                        "detail": str(js_result.get("message") or "")[:400],
                    })
            for style in inspector.inline_styles:
                css_result = _css_syntax_check(style)
                result.setdefault("checks", {}).setdefault("inline_css", []).append(css_result)
                if css_result["status"] == "failed":
                    findings.append({
                        "severity": "error",
                        "code": "css_syntax_or_structure_invalid",
                        "detail": css_result.get("reason", ""),
                    })
            for _, asset in inspector.assets:
                local_name = _safe_local_asset_name(asset)
                if local_name:
                    referenced_assets.add(local_name)
                    if local_name not in names:
                        findings.append({
                            "severity": "error",
                            "code": "bundle_dependency_missing",
                            "detail": asset[:180],
                        })

        if language in {"javascript", "js", "mjs", "cjs"} or suffix in {".js", ".mjs", ".cjs"}:
            js_files.append((filename, content))

        result["findings"] = findings
        result["status"] = (
            "failed" if any(item.get("severity") == "error" for item in findings)
            else "passed_with_warnings" if findings else "passed"
        )
        per_file.append({"filename": filename, **result})

    if html_inspectors:
        all_ids = set().union(*(item.ids for item in html_inspectors))
        all_classes = set().union(*(item.classes for item in html_inspectors))

        for filename, _ in js_files:
            if Path(filename).name.casefold() not in referenced_assets:
                bundle_findings.append({
                    "severity": "error", "code": "bundle_javascript_not_linked",
                    "detail": filename[:180],
                })
        for filename, _ in css_files:
            if Path(filename).name.casefold() not in referenced_assets:
                bundle_findings.append({
                    "severity": "error", "code": "bundle_stylesheet_not_linked",
                    "detail": filename[:180],
                })

        for filename, content in js_files:
            id_pattern = (
                r"""(?:getElementById\s*\(\s*['"]([^'"]+)['"]|"""
                r"""querySelector(?:All)?\s*\(\s*['"]#([A-Za-z_][\w:-]*)['"])"""
            )
            for match in re.finditer(id_pattern, content):
                identifier = match.group(1) or match.group(2)
                if identifier not in all_ids:
                    bundle_findings.append({
                        "severity": "error",
                        "code": "javascript_dom_id_missing",
                        "detail": f"{filename}: #{identifier}"[:180],
                    })
            class_pattern = r"""getElementsByClassName\s*\(\s*['"]([^'"]+)['"]"""
            for match in re.finditer(class_pattern, content):
                for class_name in match.group(1).split():
                    if class_name not in all_classes:
                        bundle_findings.append({
                            "severity": "error",
                            "code": "javascript_dom_class_missing",
                            "detail": f"{filename}: .{class_name}"[:180],
                        })

        for filename, content in css_files:
            selector_text = re.sub(r"/\*.*?\*/", " ", content, flags=re.S)
            for match in re.finditer(r"([^{}]+)\{", selector_text):
                selector = match.group(1).strip()
                if selector.startswith("@"):
                    continue
                for class_name in re.findall(r"\.([A-Za-z_][\w-]*)", selector):
                    if class_name not in all_classes:
                        bundle_findings.append({
                            "severity": "warning",
                            "code": "stylesheet_class_not_present_in_html",
                            "detail": f"{filename}: .{class_name}"[:180],
                        })
                for identifier in re.findall(r"#([A-Za-z_][\w:-]*)", selector):
                    if identifier not in all_ids:
                        bundle_findings.append({
                            "severity": "warning",
                            "code": "stylesheet_id_not_present_in_html",
                            "detail": f"{filename}: #{identifier}"[:180],
                        })

    all_findings = bundle_findings + [
        {
            "severity": finding["severity"],
            "code": finding["code"],
            **({"detail": finding["detail"]} if finding.get("detail") else {}),
            "filename": item["filename"],
        }
        for item in per_file for finding in item.get("findings", [])
    ]
    errors = sum(1 for item in all_findings if item["severity"] == "error")
    warnings = sum(1 for item in all_findings if item["severity"] == "warning")
    return {
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "files": per_file,
        "findings": all_findings,
        "error_count": errors,
        "warning_count": warnings,
        "checks": {
            "cross_file_contracts": "failed" if errors else "passed",
            "html_documents": len(html_inspectors),
            "javascript_files": len(js_files),
            "css_files": len(css_files),
        },
    }
