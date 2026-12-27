#!/usr/bin/env python3
"""Real Kokoro pf_dora install/build/synthesis smoke test.

This exercises the same MediaDownloadManager, VoiceInstallManager and
VoiceRuntime code paths used by the local Agent. It downloads public upstream
artifacts into a temporary AI root, builds the pinned CPU runtime, activates
the voice, and asks the Agent's ctypes runtime wrapper to synthesize pt-BR.
"""
from __future__ import annotations

import argparse
import array
import base64
import json
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
MODEL_ID = "kokoro-82m"
TEXT = "Agora vamos comparar a qualidade da fala, a pronúncia do português brasileiro, as pausas naturais e a expressividade desta nova voz."
REFERENCE_TEXT = "Olá. Esta é uma validação ponta a ponta da voz brasileira Dora."


def _tail(path: Path, limit: int = 6000) -> str:
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - limit))
            return handle.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


def _fail(message: str, state: dict | None, state_path: Path | None) -> int:
    print(message, file=sys.stderr)
    if state:
        print("JOB STATE:", json.dumps(state, ensure_ascii=False, indent=2), file=sys.stderr)
    if state_path:
        for path in (state_path.with_suffix(".log"), state_path.with_suffix(".prepare.log")):
            value = _tail(path)
            if value:
                print(f"\n===== {path.name} =====\n{value}", file=sys.stderr)
    return 1


def _write_reference_wav(output: Path, events: list[bytes], expected_sample_rate: int = 24000) -> dict:
    """Write the baseline Kokoro stream as mono PCM16 for a second-model voice-clone test."""
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("reference_audio_output_already_exists")
    if not output.parent.is_dir():
        raise ValueError("reference_audio_parent_missing")

    samples = array.array("f")
    sample_rates = set()
    for event in events:
        payload = json.loads(event.decode("utf-8"))
        if payload.get("type") != "audio":
            raise ValueError("reference_audio_event_invalid")
        pcm = base64.b64decode(payload.get("samples_f32le") or "", validate=True)
        if not pcm or len(pcm) % 4:
            raise ValueError("reference_audio_pcm_invalid")
        if sys.byteorder != "little":
            raise ValueError("reference_audio_requires_little_endian_host")
        samples.frombytes(pcm)
        sample_rates.add(int(payload.get("sample_rate_hz") or 0))
    if sample_rates != {expected_sample_rate} or not samples:
        raise ValueError("reference_audio_sample_rate_invalid")

    pcm16 = array.array("h", (
        max(-32768, min(32767, round(max(-1.0, min(1.0, value)) * 32767)))
        for value in samples
    ))
    with wave.open(str(output), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(expected_sample_rate)
        target.writeframes(pcm16.tobytes())
    return {
        "path": str(output),
        "sample_rate_hz": expected_sample_rate,
        "channels": 1,
        "samples": len(samples),
        "seconds": round(len(samples) / expected_sample_rate, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Real Kokoro pf_dora install/build/synthesis smoke test.")
    parser.add_argument("--output-wav", type=Path, help="Export the Kokoro comparison sentence as PCM16 WAV.")
    parser.add_argument("--reference-wav", type=Path, help="Export a separate Portuguese reference utterance for voice cloning.")
    args = parser.parse_args()
    sys.path.insert(0, str(AGENT_DIR))
    import media_model_manager
    import voice_install_manager
    from voice_runtime_server import VoiceRuntime

    with tempfile.TemporaryDirectory(prefix="ialocal-kokoro-e2e-") as temporary:
        root = Path(temporary) / "AI"
        downloader_python = root / "Environments" / "MediaDownloader" / "bin" / "python"
        downloader_python.parent.mkdir(parents=True, exist_ok=True)
        created = subprocess.run(
            [sys.executable, "-m", "venv", str(downloader_python.parent.parent)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if created.returncode:
            print(created.stderr[-6000:], file=sys.stderr)
            return 1
        installed = subprocess.run(
            [str(downloader_python), "-m", "pip", "install", "--disable-pip-version-check",
             "huggingface_hub>=0.34,<2"],
            capture_output=True, text=True, timeout=600, check=False,
        )
        if installed.returncode:
            print(installed.stdout[-3000:], file=sys.stderr)
            print(installed.stderr[-6000:], file=sys.stderr)
            return 1

        manager = media_model_manager.MediaDownloadManager(root, AGENT_DIR)
        installer = voice_install_manager.VoiceInstallManager(
            root, AGENT_DIR, media_model_manager.MEDIA_MODELS["tts"]
        )
        result = manager.start("tts", MODEL_ID)
        if result.get("already_downloaded"):
            prepared = installer.start_prepare_existing(MODEL_ID)
            job_id = str(prepared.get("job_id") or "")
            if not job_id:
                return _fail("Existing Kokoro download did not create a preparation job.", prepared, None)
        else:
            job_id = str(result.get("job_id") or "")
            if not job_id:
                return _fail("MediaDownloadManager did not return a job id.", result, None)

        state_path = manager._state_path(job_id)
        deadline = time.monotonic() + 2400
        last_status = ""
        state: dict = {}
        while time.monotonic() < deadline:
            try:
                # status() is the production transition that starts voice
                # preparation once the verified download reaches 'completed'.
                state = manager.status(job_id)
            except Exception as exc:
                return _fail(f"Status polling failed: {type(exc).__name__}: {exc}", state, state_path)
            status = str(state.get("status") or "")
            if status != last_status:
                print(f"[kokoro-e2e] {status}: {state.get('stage_message') or state.get('stage_label') or ''}", flush=True)
                last_status = status
            if status == "ready":
                break
            if status in {"failed", "interrupted", "cancelled", "downloaded_unprepared", "uninstalled"}:
                return _fail("Kokoro installation did not reach ready state.", state, state_path)
            time.sleep(2)
        else:
            try:
                manager.cancel(job_id)
            except Exception:
                pass
            return _fail("Kokoro install/build exceeded the 40-minute CI deadline.", state, state_path)

        active_path = root / "Executors" / "TTS" / "active.json"
        try:
            config = json.loads(active_path.read_text(encoding="utf-8"))
            runtime = VoiceRuntime(config)
            try:
                events = list(runtime.events(TEXT))
                reference_events = (
                    list(runtime.events(REFERENCE_TEXT)) if args.reference_wav else []
                )
            finally:
                runtime.close()
        except Exception as exc:
            return _fail(f"Agent VoiceRuntime synthesis failed: {type(exc).__name__}: {exc}", state, state_path)

        if not events:
            return _fail("VoiceRuntime returned no audio events.", state, state_path)
        total_samples = 0
        sample_rates = set()
        for event in events:
            payload = json.loads(event.decode("utf-8"))
            if payload.get("type") != "audio":
                return _fail("VoiceRuntime emitted a non-audio event.", state, state_path)
            pcm = base64.b64decode(payload.get("samples_f32le") or "", validate=True)
            if not pcm or len(pcm) % 4:
                return _fail("VoiceRuntime emitted invalid float32 PCM.", state, state_path)
            total_samples += len(pcm) // 4
            sample_rates.add(int(payload.get("sample_rate_hz") or 0))
        if sample_rates != {24000} or total_samples <= 0:
            return _fail("VoiceRuntime audio format validation failed.", state, state_path)

        baseline_audio = _write_reference_wav(args.output_wav, events) if args.output_wav else None
        reference_audio = None
        if args.reference_wav:
            reference_audio = _write_reference_wav(args.reference_wav, reference_events)
        print(json.dumps({
            "status": "passed",
            "model_id": MODEL_ID,
            "engine": config.get("engine"),
            "backend": config.get("backend"),
            "sample_rate_hz": 24000,
            "audio_events": len(events),
            "samples": total_samples,
            "audio_seconds": round(total_samples / 24000, 3),
            "integrity": state.get("integrity"),
            "runtime_id": config.get("runtime_id"),
            "baseline_audio": baseline_audio,
            "reference_audio": reference_audio,
        }, ensure_ascii=False, indent=2))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
