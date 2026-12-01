#!/usr/bin/env python3
"""Resident local Kokoro TTS service for IAlocal.

Binds exclusively to loopback and streams NDJSON records containing
24 kHz mono float32 PCM chunks and word-level timestamps.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
PORT = 47654
CLIENT_HEADER = "X-IAlocal-Client"
CLIENT_VALUE = "web-v1"
ALLOWED_ORIGIN = "https://kaio2571.github.io"
MAX_TEXT_CHARS = 6000
MAX_BODY_BYTES = 256_000
VOICES = {"pf_dora", "pm_alex", "pm_santa"}


def load_engine(model_path: Path, cache_dir: Path, voice_id: str):
    if not model_path.is_file():
        raise FileNotFoundError("kokoro_model_missing")
    try:
        from mediapipe.tasks.python.audio import text_to_speech
        from mediapipe.tasks.python.core import base_options
    except ImportError as exc:
        raise RuntimeError("mediapipe_tts_dependency_missing") from exc
    options = text_to_speech.TextToSpeechOptions(
        base_options=base_options.BaseOptions(model_asset_path=str(model_path)),
        default_voice_id=voice_id,
        cache_directory=str(cache_dir),
    )
    return text_to_speech.TextToSpeech.create_from_options(options)


class SpeechRuntime:
    """Serializes access to MediaPipe and scopes cancellation to one request."""

    def __init__(self, model_path: Path, cache_dir: Path, voice_id: str):
        self.model_path = model_path
        self.cache_dir = cache_dir
        self.voice_id = voice_id
        self.lock = threading.Lock()
        self.condition = threading.Condition(threading.Lock())
        self.active_operation_id: str | None = None
        self.active_stream = None
        self.cancelled_operation_ids: set[str] = set()
        self.cancelled_operation_order = deque()
        self.engine = load_engine(model_path, cache_dir, voice_id)

    def _remember_cancelled_locked(self, operation_id: str) -> None:
        if operation_id in self.cancelled_operation_ids:
            return
        if len(self.cancelled_operation_order) >= 256:
            expired = self.cancelled_operation_order.popleft()
            self.cancelled_operation_ids.discard(expired)
        self.cancelled_operation_order.append(operation_id)
        self.cancelled_operation_ids.add(operation_id)

    def _consume_cancelled_locked(self, operation_id: str) -> bool:
        if operation_id not in self.cancelled_operation_ids:
            return False
        self.cancelled_operation_ids.discard(operation_id)
        try:
            self.cancelled_operation_order.remove(operation_id)
        except ValueError:
            pass
        return True

    def cancel(self, operation_id: str) -> bool:
        if not isinstance(operation_id, str) or not operation_id or len(operation_id) > 128:
            raise ValueError("invalid_operation_id")
        with self.condition:
            self._remember_cancelled_locked(operation_id)
            stream = self.active_stream if self.active_operation_id == operation_id else None
        if stream is not None:
            stream.cancel()
        return True

    def synthesize(self, text: str, voice_id: str, operation_id: str):
        if voice_id not in VOICES:
            raise ValueError("invalid_voice")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
            raise ValueError("invalid_text")
        if not isinstance(operation_id, str) or not operation_id or len(operation_id) > 128:
            raise ValueError("invalid_operation_id")
        with self.lock:
            with self.condition:
                if self._consume_cancelled_locked(operation_id):
                    return
                self.active_operation_id = operation_id
                self.active_stream = None
            stream = None
            try:
                stream = self.engine.open_stream(
                    initial_text=text, voice_id=voice_id, finish_input=True
                )
                with self.condition:
                    self.active_stream = stream
                    cancelled_during_open = operation_id in self.cancelled_operation_ids
                if cancelled_during_open:
                    stream.cancel()
                    return
                for chunk in stream:
                    with self.condition:
                        if (self.active_operation_id != operation_id
                                or operation_id in self.cancelled_operation_ids):
                            return
                    samples = chunk.samples
                    raw = samples.astype("<f4", copy=False).tobytes()
                    timestamps = []
                    for item in getattr(chunk, "word_timestamps", []) or []:
                        timestamps.append({
                            "word": str(getattr(item, "word", ""))[:128],
                            "start_sec": float(getattr(item, "start_sec", 0.0)),
                            "end_sec": float(getattr(item, "end_sec", 0.0)),
                        })
                    yield {
                        "type": "audio",
                        "sample_rate_hz": int(getattr(chunk, "sample_rate_hz", 24000)),
                        "samples_f32le": base64.b64encode(raw).decode("ascii"),
                        "sample_count": int(len(samples)),
                        "word_timestamps": timestamps,
                    }
            finally:
                try:
                    if stream is not None:
                        stream.close()
                finally:
                    with self.condition:
                        if self.active_operation_id == operation_id:
                            self.active_operation_id = None
                            self.active_stream = None
                        self._consume_cancelled_locked(operation_id)
                        self.condition.notify_all()

    def close(self) -> None:
        self.engine.close()


class Handler(BaseHTTPRequestHandler):
    runtime: SpeechRuntime

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _origin_allowed(self) -> bool:
        return self.headers.get("Origin", "") == ALLOWED_ORIGIN

    def _headers(self, status: int = 200, *, cors: bool = True) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cors and self._origin_allowed():
            self.send_header("Access-Control-Allow-Origin", ALLOWED_ORIGIN)
            self.send_header("Vary", "Origin")
        self.send_header("Connection", "close")
        self.end_headers()

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode()
        self._headers(status)
        try:
            self.wfile.write(raw)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _trusted_client(self) -> bool:
        return (self._origin_allowed()
                and self.headers.get(CLIENT_HEADER) == CLIENT_VALUE)

    def do_OPTIONS(self) -> None:
        if not self._origin_allowed() or self.headers.get(CLIENT_HEADER) not in (None, CLIENT_VALUE):
            self.send_error(403)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", ALLOWED_ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", CLIENT_HEADER + ", Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path != "/health":
            self._json(404, {"type": "error", "error": "not_found"})
            return
        self._json(200, {
            "type": "health", "ready": True, "engine": "Kokoro-82M",
            "locale": "pt-BR", "voice_id": self.runtime.voice_id,
            "sample_rate_hz": 24000, "backend": "cpu",
        })

    def do_POST(self) -> None:
        if self.path not in {"/v1/speech", "/v1/cancel"}:
            self._json(404, {"type": "error", "error": "not_found"})
            return
        if not self._trusted_client():
            self._json(403, {"type": "error", "error": "origin_or_client_not_allowed"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY_BYTES:
            self._json(413, {"type": "error", "error": "request_size_invalid"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("invalid_request")
            if self.path == "/v1/cancel":
                operation_id = body.get("operation_id")
                if not isinstance(operation_id, str) or not operation_id or len(operation_id) > 128:
                    raise ValueError("invalid_operation_id")
                self.runtime.cancel(operation_id)
                self._json(200, {"type": "cancelled", "operation_id": operation_id})
                return
            text = body.get("text")
            voice_id = body.get("voice_id", self.runtime.voice_id)
            operation_id = body.get("operation_id")
            if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
                raise ValueError("invalid_text")
            if voice_id not in VOICES:
                raise ValueError("invalid_voice")
            if not isinstance(operation_id, str) or not operation_id or len(operation_id) > 128:
                raise ValueError("invalid_operation_id")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._json(400, {"type": "error", "error": str(exc) or "invalid_request"})
            return
        try:
            self._headers(200)
            for event in self.runtime.synthesize(text, voice_id, operation_id):
                self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
                self.wfile.flush()
            self.wfile.write(b'{"type":"complete"}\n')
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            try:
                self.wfile.write(b'{"type":"error","error":"synthesis_failed"}\n')
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=os.environ.get("IALOCAL_KOKORO_MODEL", ""))
    parser.add_argument("--cache", default=os.environ.get("IALOCAL_KOKORO_CACHE", ""))
    parser.add_argument("--voice", default=os.environ.get("IALOCAL_KOKORO_VOICE", "pf_dora"))
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if args.host != HOST:
        parser.error("Only loopback binding is supported")
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    if args.voice not in VOICES:
        parser.error("Unsupported pt-BR voice")
    if not args.model or not args.cache:
        parser.error("--model and --cache are required")
    model = Path(args.model).expanduser()
    cache = Path(args.cache).expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    runtime = SpeechRuntime(model, cache, args.voice)
    Handler.runtime = runtime
    server = ThreadingHTTPServer((HOST, args.port), Handler)
    server.daemon_threads = True
    print(json.dumps({"event": "ready", "host": HOST, "port": args.port, "voice": args.voice}))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
