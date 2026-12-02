#!/usr/bin/env python3
"""Offline ONNX optimization and measured Piper baseline comparison."""
from __future__ import annotations

import argparse
import gc
import json
import math
import statistics
import struct
import tempfile
import time
import wave
from pathlib import Path
from typing import Any


def _write_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def optimize(model: Path, output: Path) -> dict[str, Any]:
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    options.optimized_model_filepath = str(output)
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    providers = session.get_providers()
    del session
    gc.collect()
    if not output.is_file() or output.stat().st_size <= 0:
        raise RuntimeError("onnx_optimized_artifact_missing")
    return {
        "onnxruntime_version": ort.__version__,
        "provider": providers[0] if providers else "unknown",
        "optimization_level": "ORT_ENABLE_ALL",
        "optimized_bytes": output.stat().st_size,
    }


def _synthesize(voice: Any, text: str, output: Path) -> tuple[float, float, int]:
    import wave

    started = time.perf_counter()
    with wave.open(str(output), "wb") as wav_file:
        voice.synthesize_wav(text, wav_file)
    elapsed = time.perf_counter() - started
    with wave.open(str(output), "rb") as wav_file:
        frames = wav_file.getnframes()
        rate = wav_file.getframerate()
        channels = wav_file.getnchannels()
        width = wav_file.getsampwidth()
    if frames <= 0 or rate < 8000 or channels != 1 or width != 2:
        raise RuntimeError("piper_audio_smoke_invalid")
    return elapsed, frames / rate, rate


def _read_pcm(path: Path) -> tuple[int, list[int]]:
    with wave.open(str(path), "rb") as wav_file:
        if wav_file.getnchannels() != 1 or wav_file.getsampwidth() != 2:
            raise RuntimeError("piper_audio_quality_format_invalid")
        sample_rate = wav_file.getframerate()
        raw = wav_file.readframes(wav_file.getnframes())
    if sample_rate < 8000 or len(raw) < 2 or len(raw) % 2:
        raise RuntimeError("piper_audio_quality_data_invalid")
    return sample_rate, [sample[0] for sample in struct.iter_unpack("<h", raw)]


def compare_audio(reference: tuple[int, list[int]], candidate: tuple[int, list[int]]) -> dict[str, Any]:
    """Conservative numerical regression gate; this is not a perceptual MOS score."""
    reference_rate, reference_samples = reference
    candidate_rate, candidate_samples = candidate
    if reference_rate != candidate_rate or len(reference_samples) < 2 or len(candidate_samples) < 2:
        return {"passed": False, "reason": "sample_rate_or_sample_count_mismatch"}
    count = min(len(reference_samples), len(candidate_samples))
    left = reference_samples[:count]
    right = candidate_samples[:count]
    left_mean = sum(left) / count
    right_mean = sum(right) / count
    left_centered = [value - left_mean for value in left]
    right_centered = [value - right_mean for value in right]
    left_energy = sum(value * value for value in left_centered)
    right_energy = sum(value * value for value in right_centered)
    if left_energy <= 0 or right_energy <= 0:
        return {"passed": False, "reason": "silent_or_degenerate_audio"}
    cross = sum(a * b for a, b in zip(left_centered, right_centered))
    correlation = cross / math.sqrt(left_energy * right_energy)
    reference_rms = math.sqrt(sum(value * value for value in left) / count)
    error_rms = math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)) / count)
    snr_db = None if error_rms == 0 else 20 * math.log10(max(reference_rms, 1e-12) / error_rms)
    passed = correlation >= 0.999 and (snr_db is None or snr_db >= 40.0)
    return {
        "sample_rate_hz": reference_rate,
        "compared_samples": count,
        "correlation": round(correlation, 8),
        "snr_db": None if snr_db is None else round(snr_db, 3),
        "passed": passed,
        "thresholds": {"correlation_min": 0.999, "snr_db_min": 40.0},
        "scope": "numerical_waveform_similarity_not_perceptual_quality",
    }


def _benchmark(model: Path, text: str, repeats: int) -> dict[str, Any]:
    from piper import PiperVoice

    started = time.perf_counter()
    voice = PiperVoice.load(str(model), use_cuda=False)
    load_ms = (time.perf_counter() - started) * 1000
    with tempfile.TemporaryDirectory(prefix="ialocal-piper-bench-") as directory:
        output = Path(directory) / "sample.wav"
        _synthesize(voice, text, output)  # warm-up is excluded from the measured set
        timings: list[float] = []
        durations: list[float] = []
        sample_rate = 0
        for _ in range(repeats):
            elapsed, duration, rate = _synthesize(voice, text, output)
            timings.append(elapsed * 1000)
            durations.append(duration)
            sample_rate = rate
        audio = _read_pcm(output)
    median_ms = statistics.median(timings)
    median_audio_seconds = statistics.median(durations)
    return {
        "runs": repeats,
        "cold_load_ms": round(load_ms, 3),
        "median_synthesis_ms": round(median_ms, 3),
        "median_audio_seconds": round(median_audio_seconds, 4),
        "real_time_factor": round((median_ms / 1000) / median_audio_seconds, 5),
        "sample_rate_hz": sample_rate,
        "samples_ms": [round(value, 3) for value in timings],
        "_audio": audio,
    }


def benchmark(original: Path, optimized: Path, repeats: int) -> dict[str, Any]:
    text = "Olá. Esta é uma verificação local de geração de voz em português brasileiro."
    baseline = _benchmark(original, text, repeats)
    candidate = _benchmark(optimized, text, repeats)
    audio_gate = compare_audio(baseline.pop("_audio"), candidate.pop("_audio"))
    duration_delta = abs(
        candidate["median_audio_seconds"] - baseline["median_audio_seconds"]
    ) / max(baseline["median_audio_seconds"], 1e-9)
    speedup = (
        (baseline["median_synthesis_ms"] - candidate["median_synthesis_ms"])
        / max(baseline["median_synthesis_ms"], 1e-9)
    ) * 100
    return {
        "method": "same text, same CPUExecutionProvider, warm model, five wall-time repetitions, last-run PCM comparison",
        "runs_per_variant": repeats,
        "baseline": baseline,
        "optimized": candidate,
        "speedup_percent": round(speedup, 2),
        "audio_duration_delta_percent": round(duration_delta * 100, 2),
        "audio_similarity": audio_gate,
        "quality_gate": "numerical-waveform-similarity-not-perceptual-MOS",
        "promote_optimized": speedup >= 5.0 and duration_delta <= 0.05 and audio_gate["passed"],
        "promotion_rule": ">=5% lower median synthesis time, <=5% duration delta, correlation >=0.999 and SNR >=40 dB (or exact PCM)",
        "limitations": ["One deterministic Portuguese sample", "Numerical similarity does not replace human listening or perceptual MOS evaluation"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--optimized", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--mode", choices=("optimize", "benchmark"), required=True)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.repeats < 5 or args.repeats > 30:
        raise SystemExit("--repeats must be between 5 and 30")
    if args.mode == "optimize":
        payload = optimize(args.model, args.optimized)
    else:
        payload = benchmark(args.model, args.optimized, args.repeats)
    _write_report(args.report, payload)
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
