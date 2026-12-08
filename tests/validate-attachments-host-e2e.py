#!/usr/bin/env python3
"""Local E2E gate for large JSON/CSV attachments through Agent and Ollama.

Run on the target host after installing the matching IAlocal Agent:
    python tests/validate-attachments-host-e2e.py [--model qwen3:4b]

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
from urllib.request import Request, urlopen

DEFAULT_URL = "http://127.0.0.1:47653"
ORIGIN = "https://kaio2571.github.io"
CLIENT_HEADER = "X-IAlocal-Client"
CLIENT_VALUE = "web-v1"
MIB = 1024 * 1024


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
        with urlopen(request, timeout=timeout) as response:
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
    try:
        with urlopen(request, timeout=240) as response:
            for raw_line in response:
                if not raw_line.strip():
                    continue
                try:
                    event = json.loads(raw_line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise RuntimeError("chat stream emitted invalid NDJSON") from None
                if isinstance(event, dict):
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
    parser = argparse.ArgumentParser(description="Validate >1 MiB JSON/CSV through the local IAlocal Agent and Ollama")
    parser.add_argument("--url", default=DEFAULT_URL, help="loopback Agent URL")
    parser.add_argument("--model", default="", help="ready Ollama model; defaults to qwen3:4b when available")
    args = parser.parse_args()

    try:
        base_url = _loopback_url(args.url)
        health = _request_json(base_url, "/health")
        if health.get("status") not in {"ok", "healthy"} and health.get("ok") is not True:
            raise RuntimeError("Agent health endpoint did not report healthy")
        model_catalog = _request_json(base_url, "/v1/chat/models")
        if model_catalog.get("online") is not True:
            raise RuntimeError("Ollama is not reachable through the local Agent")
        models = model_catalog.get("models")
        if not isinstance(models, list):
            raise RuntimeError("Agent did not return its local model inventory")
        ready = [
            str(item.get("name"))
            for item in models
            if isinstance(item, dict)
            and item.get("ready") is True
            and isinstance(item.get("name"), str)
            and not item["name"].startswith("llama.cpp:")
        ]
        if args.model:
            if args.model not in ready:
                raise RuntimeError("Requested model is not ready in local Ollama")
            model = args.model
        else:
            model = next((name for name in ready if name == "qwen3:4b"), ready[0] if ready else "")
        if not model:
            raise RuntimeError("No ready Ollama model is available; start Ollama and install a chat model")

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
            if ingested.get("accepted_count") != 2 or not isinstance(accepted, list) or len(accepted) != 2:
                raise RuntimeError("Agent did not accept both large structured fixtures")
            attachment_ids = [
                str(item.get("attachment_id"))
                for item in accepted
                if isinstance(item, dict) and isinstance(item.get("attachment_id"), str)
            ]
            if len(attachment_ids) != 2:
                raise RuntimeError("Agent returned invalid attachment references")

            events = _stream_chat(base_url, {
                "model": model,
                "conversation_id": conversation_id,
                "messages": [{
                    "role": "user",
                    "content": (
                        "Valide os dois documentos e informe os identificadores "
                        + json_marker + " e " + csv_marker + "."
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
            for source in sources:
                if not isinstance(source, dict):
                    continue
                filename = str(source.get("filename") or "")
                structural = source.get("structural_validation")
                if not isinstance(structural, dict) or structural.get("status") != "VALIDATED":
                    raise RuntimeError(f"Structured validation missing for {filename or 'attachment'}")
                validated[filename] = structural.get("processor")
            if validated.get("stream-validation.json") != "stdlib-json-stream-v1":
                raise RuntimeError("Large JSON did not use the streaming validator")
            if validated.get("stream-validation.csv") != "stdlib-csv-stream-v1":
                raise RuntimeError("Large CSV did not use the streaming validator")
            if not any(event.get("type") == "complete" for event in events):
                error = next((event.get("error") for event in events if event.get("type") == "error"), "chat_not_completed")
                raise RuntimeError(f"Local Ollama chat did not complete: {error}")

            print("PASS: Agent + Ollama E2E")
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
