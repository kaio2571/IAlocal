#!/usr/bin/env python3
"""Local E2E gate for large JSON/CSV attachments through Agent and a local backend.

Run on the target host after installing the matching IAlocal Agent:
    python tests/validate-attachments-host-e2e.py --model <ready-local-model>

The model can be an Ollama name or a smoke-tested llama.cpp:<model-id>.
Only loopback HTTP and the configured GitHub Pages Origin are used. Temporary
attachments are deleted in a finally block.
"""
from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import sys
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DEFAULT_URL = "http://127.0.0.1:47653"
ORIGIN = "https://kaio2571.github.io"
CLIENT_HEADER = "X-IAlocal-Client"
CLIENT_VALUE = "web-v1"
MIB = 1024 * 1024
MAX_STREAM_BYTES = 4 * MIB
MAX_STREAM_LINE_BYTES = 256 * 1024
MAX_STREAM_EVENTS = 8192


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


_LOCAL_OPENER = build_opener(ProxyHandler({}), _NoRedirectHandler())


def _loopback_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "http" or not parsed.hostname or parsed.port is None:
        raise ValueError("Agent URL must be an explicit local http://host:port URL")
    try:
        loopback = ipaddress.ip_address(parsed.hostname).is_loopback
    except ValueError:
        loopback = parsed.hostname.lower() == "localhost"
    if (not loopback or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise ValueError("Agent URL must resolve to loopback only")
    return value.rstrip("/")


def _headers() -> dict[str, str]:
    return {
        "Accept": "application/json",
        "Origin": ORIGIN,
        CLIENT_HEADER: CLIENT_VALUE,
    }


def _request_json(base_url: str, route: str, payload: dict | None = None, timeout: float = 20.0) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = _headers()
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(base_url + route, data=data, headers=headers, method="GET" if data is None else "POST")
    try:
        with _LOCAL_OPENER.open(request, timeout=timeout) as response:
            raw = response.read(12 * MIB + 1)
    except HTTPError as exc:
        detail = exc.read(4096).decode("utf-8", "replace")
        raise RuntimeError(f"{route} returned HTTP {exc.code}: {detail[:240]}") from None
    except (URLError, OSError, TimeoutError) as exc:
        raise RuntimeError(f"{route} failed: {type(exc).__name__}") from None
    if len(raw) > 12 * MIB:
        raise RuntimeError(f"{route} response exceeded the local validation limit")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError(f"{route} returned invalid JSON") from None
    if not isinstance(value, dict):
        raise RuntimeError(f"{route} returned an unexpected payload")
    return value


def _stream_chat(base_url: str, payload: dict) -> list[dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = _headers()
    headers["Content-Type"] = "application/json"
    headers["Accept"] = "application/x-ndjson"
    request = Request(base_url + "/v1/chat/stream", data=data, headers=headers, method="POST")
    events = []
    event_count = 0
    total_bytes = 0
    try:
        with _LOCAL_OPENER.open(request, timeout=240) as response:
            for raw_line in response:
                total_bytes += len(raw_line)
                if len(raw_line) > MAX_STREAM_LINE_BYTES or total_bytes > MAX_STREAM_BYTES:
                    raise RuntimeError("chat stream exceeded the local validation limit")
                if not raw_line.strip():
                    continue
                try:
                    event = json.loads(raw_line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise RuntimeError("chat stream emitted invalid NDJSON") from None
                if isinstance(event, dict):
                    event_count += 1
                    if event_count > MAX_STREAM_EVENTS:
                        raise RuntimeError("chat stream emitted too many events")
                    if event.get("type") in ("attachment_context", "error", "complete"):
                        events.append(event)
    except HTTPError as exc:
        detail = exc.read(4096).decode("utf-8", "replace")
        raise RuntimeError(f"chat stream returned HTTP {exc.code}: {detail[:240]}") from None
    except (URLError, OSError, TimeoutError) as exc:
        raise RuntimeError(f"chat stream failed: {type(exc).__name__}") from None
    return events


def _large_fixtures() -> tuple[bytes, bytes, str, str]:
    token = uuid.uuid4().hex[:12].upper()
    json_marker = "IALOCAL_JSON_STREAM_" + token
    csv_marker = "IALOCAL_CSV_STREAM_" + token
    json_source = (
        '{"probe":"' + json_marker + '","records":[{"valid":true}]}'
        + (" " * (1200 * 1024))
    ).encode("utf-8")
    csv_header = "marker,description\n"
    csv_row = csv_marker + "," + ("x" * 40000) + "\n"
    csv_source = (csv_header + csv_row * 32).encode("utf-8")
    if len(json_source) <= MIB or len(csv_source) <= MIB:
        raise RuntimeError("E2E fixture did not exceed the Deep Inspection threshold")
    return json_source, csv_source, json_marker, csv_marker


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate >1 MiB JSON/CSV through the local IAlocal Agent and a local inference backend")
    parser.add_argument("--url", default=DEFAULT_URL, help="loopback Agent URL")
    parser.add_argument("--model", default="", help="ready Ollama model or smoke-tested llama.cpp:<model-id>; defaults to a ready Ollama model")
    args = parser.parse_args()

    try:
        base_url = _loopback_url(args.url)
        health = _request_json(base_url, "/health")
        if health.get("status") not in {"ok", "healthy"} and health.get("ok") is not True:
            raise RuntimeError("Agent health endpoint did not report healthy")
        model_catalog = _request_json(base_url, "/v1/chat/models")
        models = model_catalog.get("models")
        if not isinstance(models, list):
            raise RuntimeError("Agent did not return its local model inventory")
        ready_ollama = [
            str(item.get("name"))
            for item in models
            if isinstance(item, dict)
            and item.get("ready") is True
            and isinstance(item.get("name"), str)
            and not item["name"].startswith("llama.cpp:")
        ]
        ready_llama = [
            str(item.get("name"))
            for item in models
            if isinstance(item, dict)
            and item.get("ready") is True
            and item.get("backend") == "llama.cpp"
            and isinstance(item.get("name"), str)
            and item["name"].startswith("llama.cpp:")
        ]
        if args.model and args.model.startswith("llama.cpp:"):
            if args.model not in ready_llama:
                raise RuntimeError("Requested llama.cpp model is not ready or has not passed its smoke test")
            model = args.model
            backend = "llama.cpp"
        else:
            if model_catalog.get("online") is not True:
                raise RuntimeError("Ollama is not reachable through the local Agent")
            if args.model:
                if args.model not in ready_ollama:
                    raise RuntimeError("Requested model is not ready in local Ollama")
                model = args.model
            else:
                model = next((name for name in ready_ollama if name == "qwen3:4b"),
                             ready_ollama[0] if ready_ollama else "")
            if not model:
                raise RuntimeError("No ready Ollama model is available; start Ollama and install a chat model")
            backend = "ollama"

        conversation_id = uuid.uuid4().hex
        attachment_ids: list[str] = []
        json_source, csv_source, json_marker, csv_marker = _large_fixtures()
        files = [
            {"filename": "stream-validation.json", "content_base64": base64.b64encode(json_source).decode("ascii")},
            {"filename": "stream-validation.csv", "content_base64": base64.b64encode(csv_source).decode("ascii")},
        ]
        try:
            ingested = _request_json(
                base_url,
                "/v1/chat/attachments/ingest",
                {"conversation_id": conversation_id, "files": files},
                timeout=90,
            )
            accepted = ingested.get("attachments")
            if isinstance(accepted, list):
                attachment_ids = [
                    str(item.get("attachment_id"))
                    for item in accepted
                    if isinstance(item, dict) and isinstance(item.get("attachment_id"), str)
                ]
            if ingested.get("accepted_count") != 2 or not isinstance(accepted, list) or len(accepted) != 2:
                raise RuntimeError("Agent did not accept both large structured fixtures")
            if len(attachment_ids) != 2:
                raise RuntimeError("Agent returned invalid attachment references")

            events = _stream_chat(base_url, {
                "model": model,
                "conversation_id": conversation_id,
                "messages": [{
                    "role": "user",
                    "content": (
                        "Leia os dois anexos.\n"
                        "JSON: copie exatamente a string do valor da chave probe.\n"
                        "CSV: ignore a primeira linha, que e apenas o cabecalho "
                        "marker,description. A segunda linha fisica e a primeira linha "
                        "de dados. Copie exatamente o primeiro campo dessa segunda "
                        "linha, ou seja, todos os caracteres antes da primeira virgula. "
                        "Nao devolva o nome da coluna marker.\n"
                        "Responda somente com os dois valores, um por linha, sem rotulos."
                    ),
                }],
                "attachments": attachment_ids,
            })
            context_event = next((event for event in events if event.get("type") == "attachment_context"), None)
            if context_event is None:
                error = next((event.get("error") for event in events if event.get("type") == "error"), "missing_attachment_context")
                raise RuntimeError(f"Agent did not emit attachment context: {error}")
            context = context_event.get("context")
            sources = context.get("sources") if isinstance(context, dict) else None
            if not isinstance(sources, list) or len(sources) != 2:
                raise RuntimeError("Deep Inspection did not return exactly two source records")

            validated = {}
            retrieval_diagnostics = {}
            for source in sources:
                if not isinstance(source, dict):
                    continue
                filename = str(source.get("filename") or "")
                structural = source.get("structural_validation")
                if not isinstance(structural, dict) or structural.get("status") != "VALIDATED":
                    raise RuntimeError(f"Structured validation missing for {filename or 'attachment'}")
                if source.get("coverage") != "selected_segments":
                    raise RuntimeError(f"Unexpected model coverage for {filename or 'attachment'}")
                if source.get("index_status") != "ready" or source.get("index_coverage") != "full_source_indexed":
                    raise RuntimeError(f"Deep Inspection index is not ready for {filename or 'attachment'}")
                segments = source.get("segments")
                if not isinstance(segments, list) or not segments:
                    raise RuntimeError(f"No selected retrieval segment for {filename or 'attachment'}")
                validated[filename] = structural.get("processor")
                retrieval_diagnostics[filename] = [
                    {
                        "matched_terms": segment.get("matched_terms"),
                        "locator": segment.get("locator"),
                        "content_chars": segment.get("content_chars"),
                    }
                    for segment in segments[:3]
                    if isinstance(segment, dict)
                ]
            if validated.get("stream-validation.json") != "stdlib-json-stream-v1":
                raise RuntimeError("Large JSON did not use the streaming validator")
            if validated.get("stream-validation.csv") != "stdlib-csv-stream-v1":
                raise RuntimeError("Large CSV did not use the streaming validator")
            completed_events = [event for event in events if event.get("type") == "complete"]
            if not completed_events:
                error = next((event.get("error") for event in events if event.get("type") == "error"), "chat_not_completed")
                raise RuntimeError(f"Local Ollama chat did not complete: {error}")
            completion = completed_events[-1].get("result")
            response_text = completion.get("content") if isinstance(completion, dict) else None
            if not isinstance(response_text, str) or not response_text.strip():
                raise RuntimeError("Local Ollama returned no textual answer")
            missing_values = [
                marker for marker in (json_marker, csv_marker)
                if marker.casefold() not in response_text.casefold()
            ]
            if missing_values:
                print("DIAGNOSTIC: exact marker extraction failed")
                print("DONE_REASON:", completion.get("done_reason"))
                print("PROMPT_EVAL_COUNT:", completion.get("prompt_eval_count"))
                print("EVAL_COUNT:", completion.get("eval_count"))
                print("RESPONSE_CHARS:", len(response_text))
                print("RESPONSE:", repr(response_text[:1500]))
                print("MISSING_MARKERS:", missing_values)
                print("RETRIEVAL_METADATA:", json.dumps(retrieval_diagnostics, ensure_ascii=False, sort_keys=True))
                if backend == "ollama" and completion.get("done_reason") == "length":
                    raise RuntimeError("Ollama generation reached its output limit before exact marker extraction")
                raise RuntimeError("Local model did not recover both exact marker values from the selected attachment segments")

            print(f"PASS: Agent + {backend} E2E")
            print(f"Backend: {backend}")
            print(f"Model: {model}")
            print(f"JSON bytes: {len(json_source)} | CSV bytes: {len(csv_source)}")
            print("Structural validation: JSON and CSV both VALIDATED")
            print("Deep Inspection: source indexed and context returned")
        finally:
            if attachment_ids:
                _request_json(
                    base_url,
                    "/v1/chat/attachments/delete",
                    {"conversation_id": conversation_id, "attachment_ids": attachment_ids},
                    timeout=30,
                )
        return 0
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
