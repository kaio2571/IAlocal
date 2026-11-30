#!/usr/bin/env python3
"""Resident local Kokoro TTS service for IAlocal.

The service binds only to loopback. It streams NDJSON records containing
24 kHz mono float32 PCM chunks and word-level timestamps.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
PORT = 47654
CLIENT_HEADER = "X-IAlocal-Client"
CLIENT_VALUE = "web-v1"
ALLOWED_ORIGIN = "https://kaio2571.github.io"
MAX_TEXT_CHARS = 6000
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
    def __init__(self, model_path: Path, cache_dir: Path, voice_id: str):
        self.model_path = model_path
        self.cache_dir = cache_dir
        self.voice_id = voice_id
        self.lock = threading.Lock()
        self.engine = load_engine(model_path, cache_dir, voice_id)

    def cancel(self) -> None:
        # MediaPipe documents cancel() for in-flight unary and streaming synthesis.
        self.engine.cancel()

    def synthesize(self, text: str, voice_id: str):
        if voice_id not in VOICES:
            raise ValueError("invalid_voice")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
            raise ValueError("invalid_text")
        # MediaPipe's Python task instance is kept resident and calls are serialized.
        with self.lock:
            for chunk in self.engine.synthesize_stream(text, voice_id=voice_id):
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
        if self.path == "/v1/cancel":
            if not self._origin_allowed() or self.headers.get(CLIENT_HEADER) != CLIENT_VALUE:
                self._json(403, {"type": "error", "error": "origin_or_client_not_allowed"})
                return
            try:
                self.runtime.cancel()
                self._json(200, {"type": "cancelled"})
            except Exception:
                self._json(500, {"type": "error", "error": "cancel_failed"})
            return
        if self.path != "/v1/speech":
            self._json(404, {"type": "error", "error": "not_found"})
            return
        if not self._origin_allowed() or self.headers.get(CLIENT_HEADER) != CLIENT_VALUE:
            self._json(403, {"type": "error", "error": "origin_or_client_not_allowed"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 256_000:
            self._json(413, {"type": "error", "error": "request_size_invalid"})
            return
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("invalid_request")
            text = body.get("text")
            voice_id = body.get("voice_id", self.runtime.voice_id)
            if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS:
                raise ValueError("invalid_text")
            if voice_id not in VOICES:
                raise ValueError("invalid_voice")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._json(400, {"type": "error", "error": str(exc) or "invalid_request"})
            return

        self._headers(200)
        try:
            for event in self.runtime.synthesize(text, voice_id):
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
    if args.voice not in VOICES:
        parser.error("Unsupported pt-BR voice")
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
        runtime.engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
