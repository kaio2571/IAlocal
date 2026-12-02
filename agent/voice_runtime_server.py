#!/usr/bin/env python3
"""Private loopback TTS runtime used by the IAlocal Agent."""
from __future__ import annotations

import argparse
import base64
import ctypes
import hmac
import json
import re
import struct
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


def _audio_event(samples_f32le: bytes, sample_rate: int) -> bytes:
    return (
        json.dumps({
            "type": "audio",
            "samples_f32le": base64.b64encode(samples_f32le).decode("ascii"),
            "sample_rate_hz": sample_rate,
        }, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _int16_to_float32(raw: bytes) -> bytes:
    if not raw or len(raw) % 2:
        raise ValueError("invalid_piper_audio_chunk")
    count = len(raw) // 2
    samples = struct.unpack("<" + "h" * count, raw)
    return struct.pack("<" + "f" * count, *(sample / 32768.0 for sample in samples))


def _kokoro_sentences(text: str) -> list[str]:
    sentences = [part.strip() for part in re.split(r"(?<=[.!?;:])\s+", text) if part.strip()]
    chunks: list[str] = []
    for sentence in sentences or [text.strip()]:
        words = sentence.split()
        current: list[str] = []
        size = 0
        for word in words:
            next_size = size + len(word) + (1 if current else 0)
            if current and next_size > 260:
                chunks.append(" ".join(current))
                current, size = [], 0
            current.append(word)
            size += len(word) + (1 if len(current) > 1 else 0)
        if current:
            chunks.append(" ".join(current))
    return chunks


class _KokoroParams(ctypes.Structure):
    _fields_ = [
        ("abi_version", ctypes.c_int),
        ("n_threads", ctypes.c_int),
        ("verbosity", ctypes.c_int),
        ("length_scale", ctypes.c_float),
        ("espeak_lang", ctypes.c_char * 32),
        ("backend", ctypes.c_int),
        ("device", ctypes.c_int),
    ]


class _KokoroAudio(ctypes.Structure):
    _fields_ = [
        ("samples", ctypes.POINTER(ctypes.c_float)),
        ("n_samples", ctypes.c_int),
        ("sample_rate", ctypes.c_int),
        ("channels", ctypes.c_int),
    ]


class VoiceRuntime:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.engine = str(config.get("engine") or "")
        self.lock = threading.Lock()
        self.piper_voice = None
        self.kokoro_lib = None
        self.kokoro_context = None
        self.backend = "unknown"
        if self.engine == "piper":
            self._load_piper()
        elif self.engine == "kokoro.cpp":
            self._load_kokoro()
        else:
            raise RuntimeError("unsupported_voice_engine")

    def _load_piper(self) -> None:
        from piper import PiperVoice
        model = Path(str(self.config["model_path"]))
        config = Path(str(self.config.get("config_path") or ""))
        if not model.is_file() or not config.is_file():
            raise RuntimeError("piper_voice_artifacts_missing")
        # Use the exact config validated and recorded during installation instead
        # of relying on Piper's implicit sidecar-name discovery.
        self.piper_voice = PiperVoice.load(str(model), config_path=str(config), use_cuda=False)
        self.backend = "CPUExecutionProvider"

    def _load_kokoro(self) -> None:
        library = Path(str(self.config["library_path"]))
        model = Path(str(self.config["model_path"]))
        voice = Path(str(self.config["voice_path"]))
        if not library.is_file() or not model.is_file() or not voice.is_file():
            raise RuntimeError("kokoro_voice_artifacts_missing")
        lib = ctypes.CDLL(str(library))
        lib.kokoro_context_default_params.restype = _KokoroParams
        lib.kokoro_init_from_file.argtypes = [ctypes.c_char_p, _KokoroParams]
        lib.kokoro_init_from_file.restype = ctypes.c_void_p
        lib.kokoro_load_voice_pack.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.kokoro_load_voice_pack.restype = ctypes.c_int
        lib.kokoro_synthesize_audio.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(_KokoroAudio)]
        lib.kokoro_synthesize_audio.restype = ctypes.c_int
        lib.kokoro_audio_free.argtypes = [ctypes.POINTER(_KokoroAudio)]
        lib.kokoro_free.argtypes = [ctypes.c_void_p]
        lib.kokoro_last_error.restype = ctypes.c_char_p
        lib.kokoro_backend_name.argtypes = [ctypes.c_void_p]
        lib.kokoro_backend_name.restype = ctypes.c_char_p
        params = lib.kokoro_context_default_params()
        params.n_threads = max(1, min(4, int(self.config.get("threads") or 2)))
        params.verbosity = 0
        params.length_scale = 1.0
        params.espeak_lang = b"pt-br"
        backend = str(self.config.get("backend") or "cpu").lower()
        params.backend = 2 if backend == "vulkan" else 1
        params.device = 0
        context = lib.kokoro_init_from_file(str(model).encode(), params)
        if not context:
            raise RuntimeError("kokoro_model_load_failed")
        if lib.kokoro_load_voice_pack(context, str(voice).encode()) != 0:
            lib.kokoro_free(context)
            raise RuntimeError("kokoro_voice_pack_load_failed")
        name = lib.kokoro_backend_name(context)
        self.kokoro_lib = lib
        self.kokoro_context = context
        self.backend = name.decode("utf-8", "replace") if name else backend

    def events(self, text: str):
        with self.lock:
            if self.engine == "piper":
                yield from self._piper_events(text)
            else:
                yield from self._kokoro_events(text)

    def _piper_events(self, text: str):
        for chunk in self.piper_voice.synthesize(text):
            raw = getattr(chunk, "audio_int16_bytes", b"")
            sample_rate = int(getattr(chunk, "sample_rate", 0) or 0)
            sample_width = int(getattr(chunk, "sample_width", 2) or 2)
            if sample_width != 2 or sample_rate < 8000 or sample_rate > 96000:
                raise RuntimeError("piper_audio_format_unsupported")
            if raw:
                yield _audio_event(_int16_to_float32(raw), sample_rate)

    def _kokoro_events(self, text: str):
        lib = self.kokoro_lib
        context = self.kokoro_context
        for sentence in _kokoro_sentences(text):
            audio = _KokoroAudio()
            status = lib.kokoro_synthesize_audio(context, sentence.encode("utf-8"), ctypes.byref(audio))
            if status != 0 or not audio.samples or audio.n_samples <= 0:
                lib.kokoro_audio_free(ctypes.byref(audio))
                raise RuntimeError("kokoro_synthesis_failed")
            try:
                if audio.sample_rate < 8000 or audio.sample_rate > 96000 or audio.channels != 1:
                    raise RuntimeError("kokoro_audio_format_unsupported")
                raw = ctypes.string_at(audio.samples, audio.n_samples * ctypes.sizeof(ctypes.c_float))
                yield _audio_event(raw, int(audio.sample_rate))
            finally:
                lib.kokoro_audio_free(ctypes.byref(audio))

    def close(self) -> None:
        if self.kokoro_lib is not None and self.kokoro_context:
            self.kokoro_lib.kokoro_free(self.kokoro_context)
            self.kokoro_context = None


def serve(config_path: Path, host: str, port: int, token: str) -> int:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    runtime = VoiceRuntime(config)

    class Handler(BaseHTTPRequestHandler):
        server_version = "IAlocalVoiceRuntime/1"

        def log_message(self, _format: str, *_args: Any) -> None:
            return

        def _authorized(self) -> bool:
            supplied = self.headers.get("X-IAlocal-Voice-Token", "")
            return bool(supplied) and hmac.compare_digest(supplied, token)

        def _json(self, status: int, body: dict[str, Any]) -> None:
            encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:
            if self.path != "/health" or not self._authorized():
                self._json(403, {"error": "forbidden"})
                return
            self._json(200, {
                "status": "ok", "engine": runtime.engine,
                "backend": runtime.backend, "model_id": config.get("model_id"),
            })

        def do_POST(self) -> None:
            if self.path != "/v1/speech" or not self._authorized():
                self._json(403, {"error": "forbidden"})
                return
            if self.headers.get("Content-Type", "").split(";", 1)[0].lower() != "application/json":
                self._json(415, {"error": "application_json_required"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length < 2 or length > 32768:
                self._json(413, {"error": "invalid_request_size"})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                text = payload.get("text") if isinstance(payload, dict) else None
                if not isinstance(text, str) or not text.strip() or len(text) > 6000:
                    raise ValueError("invalid_text")
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                self._json(400, {"error": "invalid_text"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                for event in runtime.events(text.strip()):
                    self.wfile.write(event)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            except Exception as exc:
                traceback.print_exc()
                try:
                    event = (json.dumps({"type": "error", "error": "speech_generation_failed", "detail": type(exc).__name__}) + "\n").encode()
                    self.wfile.write(event)
                    self.wfile.flush()
                except OSError:
                    return

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
        runtime.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=47655)
    parser.add_argument("--token", required=True)
    args = parser.parse_args()
    if args.host != "127.0.0.1" or args.port < 1024 or args.port > 65535 or len(args.token) < 32:
        raise SystemExit("invalid_runtime_binding")
    return serve(args.config, args.host, args.port, args.token)


if __name__ == "__main__":
    raise SystemExit(main())
